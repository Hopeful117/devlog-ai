package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunk;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Story 0276 D2/D3: builds the excerpt of an oversized, semantically matched ADR.
 *
 * <p>A pure function of the pinned file content, the matched chunk hits and the character limit.
 * The chunks are recomputed with {@link AdrMarkdownChunker}; a hit is used only when its ordinal
 * and hash match the recomputed chunk, so the stored index only chooses which bytes of the pinned
 * file are admitted and indexed text is never evidence (ADR-080 D14).
 *
 * <p>The excerpt is the header (start of the file up to the end of the {@code Status} section,
 * bounded) followed by the matched chunks in document order. The budget goes to the best chunk
 * first; a chunk that does not fit is cut. Omitted parts are marked with {@link #SEPARATOR}.
 *
 * <p>Story 0277 D1: when chunk 0 is among the valid hits, the prefix up to the end of chunk 0
 * replaces the header and every range is served in document order, so the prefix comes first and
 * the other chunks get what remains of the limit.
 *
 * <p>Story 0279 D1: when chunk 0 is a valid hit but not the best one and is not near-tied with
 * the best hit (distance gap above the configured threshold), the best chunk is served first after
 * the Status header and the prefix only gets what remains.
 *
 * <p>When no excerpt applies (no valid hit besides chunk 0, only the prefix got budget, or the
 * limit is too small) the result is empty and the caller keeps the prefix.
 */
public final class AdrExcerptBuilder {

    public static final String REASON_PREFIX = "EXCERPT:chunks=";
    static final String SEPARATOR = com.hopeful117.devlogai.repositorycontext.DeliveredRanges.SEPARATOR;
    static final int MAX_HEADER_CHARACTERS = 800;
    /** Below this many characters for chunk content, a prefix is more useful than an excerpt. */
    static final int MIN_CHUNK_CHARACTERS = 200;
    /** Story 0279: a negative near-tie distance disables the best-chunk-first rule. */
    public static final double DISABLED_NEAR_TIE = -1.0;

    private static final Pattern HEADING = Pattern.compile("^ {0,3}#{1,3}[ \\t]+(.*)$", Pattern.MULTILINE);
    private static final Pattern STATUS = Pattern.compile("^(?:\\d+\\.\\s*)?Status\\b.*", Pattern.CASE_INSENSITIVE);

    private AdrExcerptBuilder() {
    }

    public record Excerpt(String text, List<Integer> chunkOrdinals, List<CharRange> ranges) {
        public Excerpt {
            chunkOrdinals = List.copyOf(chunkOrdinals);
            ranges = List.copyOf(ranges);
        }

        public String reason() {
            StringBuilder reason = new StringBuilder(REASON_PREFIX);
            for (int index = 0; index < chunkOrdinals.size(); index++) {
                if (index > 0) reason.append(',');
                reason.append(chunkOrdinals.get(index));
            }
            return reason.toString();
        }
    }

    public static Optional<Excerpt> build(String content, String adrNumber, List<ChunkHit> hits, int limit) {
        return build(content, adrNumber, hits, limit, DISABLED_NEAR_TIE);
    }

    /**
     * Story 0279 D1: as {@link #build(String, String, List, int)}, but when chunk 0 is a valid hit
     * that is not the best one and its distance exceeds the best hit's by more than
     * {@code nearTieDistance}, the best chunk is served first after the Status header and the
     * prefix only gets the remainder. A negative {@code nearTieDistance} keeps Story 0277 D1.
     */
    public static Optional<Excerpt> build(String content, String adrNumber, List<ChunkHit> hits, int limit,
                                          double nearTieDistance) {
        if (content == null || hits == null || hits.isEmpty() || adrNumber == null) return Optional.empty();
        String normalized = AdrMarkdownChunker.normalize(content);
        if (normalized.length() <= limit) return Optional.empty();

        final List<DocumentChunk> chunks;
        try {
            chunks = AdrMarkdownChunker.chunk(adrNumber, normalized);
        } catch (RuntimeException invalid) {
            return Optional.empty();
        }
        byte[] bytes = normalized.getBytes(StandardCharsets.UTF_8);

        // Story 0277 D1: a valid hit on chunk 0 makes the prefix (up to the end of chunk 0) one of
        // the matched ranges, served first; otherwise the Status header opens the excerpt.
        boolean prefixHit = false;
        int headerEnd = headerEnd(normalized);
        // Matched chunks, best first, hash-verified.
        List<int[]> matched = new ArrayList<>(); // {ordinal, start, end}
        for (ChunkHit hit : hits) {
            if (hit.ordinal() < 0 || hit.ordinal() >= chunks.size()) continue;
            DocumentChunk chunk = chunks.get(hit.ordinal());
            if (chunk.ordinal() != hit.ordinal() || !chunk.chunkHash().equals(hit.chunkHash())) continue;
            if (matched.stream().anyMatch(other -> other[0] == hit.ordinal())) continue;
            int end = charOffset(bytes, chunk.endByte());
            if (hit.ordinal() == 0) {
                prefixHit = true;
                matched.add(new int[] {0, 0, end});
                continue;
            }
            int start = charOffset(bytes, chunk.startByte());
            matched.add(new int[] {hit.ordinal(), start, end});
        }
        if (prefixHit && bestChunkFirst(hits, matched, nearTieDistance)) {
            return bestFirstExcerpt(normalized, matched, headerEnd, limit);
        }
        int head = prefixHit ? 0 : headerEnd;
        matched.removeIf(range -> range[0] != 0 && Math.max(range[1], head) >= range[2]);
        for (int[] range : matched) {
            if (range[0] != 0) range[1] = Math.max(range[1], head);
        }
        if (matched.stream().noneMatch(range -> range[0] != 0)) return Optional.empty();

        // Budget: the header (no prefix hit), then the best chunk first; with a prefix hit, every
        // range in document order so the prefix is served first. Separators are reserved first.
        int remaining = limit - head;
        Map<Integer, Integer> allocation = new HashMap<>();
        List<int[]> documentOrder = new ArrayList<>(matched);
        documentOrder.sort(Comparator.comparingInt(range -> range[1]));
        for (int[] range : prefixHit ? documentOrder : matched) {
            int separatorCost = separatorCost(range, head, allocation.isEmpty());
            int available = remaining - separatorCost;
            if (available < MIN_CHUNK_CHARACTERS) break;
            int length = Math.min(range[2] - range[1], available);
            allocation.put(range[0], length);
            remaining -= length + separatorCost;
        }
        // Only the prefix got budget: that is plain prefix admission, not an excerpt.
        if (allocation.keySet().stream().noneMatch(ordinal -> ordinal != 0)) return Optional.empty();

        StringBuilder text = new StringBuilder(normalized.substring(0, head));
        List<CharRange> ranges = new ArrayList<>();
        if (head > 0) ranges.add(new CharRange(0, head));
        List<Integer> ordinals = new ArrayList<>();
        int cursor = head;
        for (int[] range : documentOrder) {
            Integer length = allocation.get(range[0]);
            if (length == null) continue;
            if (range[1] > cursor) text.append(SEPARATOR);
            int end = range[1] + length;
            text.append(normalized, range[1], end);
            ranges.add(new CharRange(range[1], end));
            ordinals.add(range[0]);
            cursor = end;
        }
        if (cursor < normalized.length()) text.append(SEPARATOR);
        if (text.length() > limit) return Optional.empty();
        return Optional.of(new Excerpt(text.toString(), ordinals, ranges));
    }

    /**
     * Story 0279 D1: chunk 0 is a valid hit but not the best valid one, and it is not near-tied:
     * {@code distance(chunk 0) - distance(best) > nearTieDistance}. Always false when the
     * threshold is negative.
     */
    private static boolean bestChunkFirst(List<ChunkHit> hits, List<int[]> matched, double nearTieDistance) {
        if (nearTieDistance < 0 || matched.isEmpty() || matched.get(0)[0] == 0) return false;
        Double best = distanceOf(hits, matched.get(0)[0]);
        Double prefix = distanceOf(hits, 0);
        return best != null && prefix != null && prefix - best > nearTieDistance;
    }

    private static Double distanceOf(List<ChunkHit> hits, int ordinal) {
        for (ChunkHit hit : hits) {
            if (hit.ordinal() == ordinal) return hit.distance();
        }
        return null;
    }

    /**
     * Story 0279 D1: the Status header, then the other matched chunks in rank order (best first),
     * as in Story 0276; what remains extends the opening range toward the end of chunk 0. Ranges
     * are emitted in document order. Empty when no chunk besides chunk 0 gets budget.
     */
    private static Optional<Excerpt> bestFirstExcerpt(String normalized, List<int[]> matched, int head, int limit) {
        int prefixEnd = 0;
        List<int[]> others = new ArrayList<>(); // rank order
        for (int[] range : matched) {
            if (range[0] == 0) {
                prefixEnd = range[2];
                continue;
            }
            int start = Math.max(range[1], head);
            if (start < range[2]) others.add(new int[] {range[0], start, range[2]});
        }
        if (others.isEmpty()) return Optional.empty();

        int remaining = limit - head;
        Map<Integer, Integer> allocation = new HashMap<>();
        for (int[] range : others) {
            int separatorCost = separatorCost(range, head, allocation.isEmpty());
            int available = remaining - separatorCost;
            if (available < MIN_CHUNK_CHARACTERS) break;
            int length = Math.min(range[2] - range[1], available);
            allocation.put(range[0], length);
            remaining -= length + separatorCost;
        }
        if (allocation.isEmpty()) return Optional.empty();

        List<int[]> documentOrder = new ArrayList<>(others);
        documentOrder.removeIf(range -> !allocation.containsKey(range[0]));
        documentOrder.sort(Comparator.comparingInt(range -> range[1]));
        // The remainder extends the header toward the end of chunk 0, never into an admitted range.
        int openEnd = Math.max(head, Math.min(prefixEnd, head + Math.max(0, remaining)));
        openEnd = Math.min(openEnd, documentOrder.get(0)[1]);

        StringBuilder text = new StringBuilder(normalized.substring(0, openEnd));
        List<CharRange> ranges = new ArrayList<>();
        List<Integer> ordinals = new ArrayList<>();
        if (openEnd > 0) ranges.add(new CharRange(0, openEnd));
        if (openEnd > head) ordinals.add(0);
        int cursor = openEnd;
        for (int[] range : documentOrder) {
            int end = range[1] + allocation.get(range[0]);
            if (range[1] > cursor) text.append(SEPARATOR);
            text.append(normalized, range[1], end);
            ranges.add(new CharRange(range[1], end));
            ordinals.add(range[0]);
            cursor = end;
        }
        if (cursor < normalized.length()) text.append(SEPARATOR);
        if (text.length() > limit) return Optional.empty();
        return Optional.of(new Excerpt(text.toString(), ordinals, ranges));
    }

    /**
     * Characters reserved for the separators that admitting {@code range} adds: for the first
     * range, one before it (unless adjacent to the header) and the trailing one; afterwards at most
     * one per range (counted conservatively).
     */
    private static int separatorCost(int[] range, int headerEnd, boolean first) {
        if (!first) return SEPARATOR.length();
        return (range[1] > headerEnd ? SEPARATOR.length() : 0) + SEPARATOR.length();
    }

    /**
     * Story 0277 D3: character ranges, in the normalized content, of the hits whose ordinal and hash
     * match the recomputed chunks. Used only for the trace; never text.
     */
    public static Map<Integer, CharRange> verifiedChunkRanges(String content, String adrNumber, List<ChunkHit> hits) {
        if (content == null || adrNumber == null || hits == null || hits.isEmpty()) return Map.of();
        String normalized = AdrMarkdownChunker.normalize(content);
        final List<DocumentChunk> chunks;
        try {
            chunks = AdrMarkdownChunker.chunk(adrNumber, normalized);
        } catch (RuntimeException invalid) {
            return Map.of();
        }
        byte[] bytes = normalized.getBytes(StandardCharsets.UTF_8);
        Map<Integer, CharRange> ranges = new HashMap<>();
        for (ChunkHit hit : hits) {
            if (hit.ordinal() < 0 || hit.ordinal() >= chunks.size()) continue;
            DocumentChunk chunk = chunks.get(hit.ordinal());
            if (chunk.ordinal() != hit.ordinal() || !chunk.chunkHash().equals(hit.chunkHash())) continue;
            ranges.put(hit.ordinal(), new CharRange(charOffset(bytes, chunk.startByte()), charOffset(bytes, chunk.endByte())));
        }
        return Map.copyOf(ranges);
    }

    /** End of the {@code Status} section, bounded; else the end of the title block. */
    static int headerEnd(String normalized) {
        Matcher matcher = HEADING.matcher(normalized);
        List<int[]> headings = new ArrayList<>(); // {start, isStatus}
        while (matcher.find()) {
            headings.add(new int[] {matcher.start(), STATUS.matcher(matcher.group(1).trim()).matches() ? 1 : 0});
        }
        int end = -1;
        for (int index = 0; index < headings.size(); index++) {
            if (headings.get(index)[1] == 1) {
                end = index + 1 < headings.size() ? headings.get(index + 1)[0] : normalized.length();
                break;
            }
        }
        if (end < 0) {
            end = headings.size() > 1 ? headings.get(1)[0] : 0;
        }
        return Math.min(end, MAX_HEADER_CHARACTERS);
    }

    private static int charOffset(byte[] bytes, int byteOffset) {
        return new String(bytes, 0, Math.min(byteOffset, bytes.length), StandardCharsets.UTF_8).length();
    }
}
