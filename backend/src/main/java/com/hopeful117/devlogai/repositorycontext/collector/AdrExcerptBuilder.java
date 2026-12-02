package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;
import com.hopeful117.devlogai.retrieval.chunking.AdrChunk;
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
 * When no excerpt applies (no valid hit, the best hit is the first chunk, or the limit is too
 * small) the result is empty and the caller keeps the prefix.
 */
public final class AdrExcerptBuilder {

    public static final String REASON_PREFIX = "EXCERPT:chunks=";
    static final String SEPARATOR = "\n\n[… excerpt: lines omitted …]\n\n";
    static final int MAX_HEADER_CHARACTERS = 800;
    /** Below this many characters for chunk content, a prefix is more useful than an excerpt. */
    static final int MIN_CHUNK_CHARACTERS = 200;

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
        if (content == null || hits == null || hits.isEmpty() || adrNumber == null) return Optional.empty();
        String normalized = AdrMarkdownChunker.normalize(content);
        if (normalized.length() <= limit) return Optional.empty();
        if (hits.getFirst().ordinal() == 0) return Optional.empty();

        final List<AdrChunk> chunks;
        try {
            chunks = AdrMarkdownChunker.chunk(adrNumber, normalized);
        } catch (RuntimeException invalid) {
            return Optional.empty();
        }
        byte[] bytes = normalized.getBytes(StandardCharsets.UTF_8);

        int headerEnd = headerEnd(normalized);
        // Matched chunks, best first, after the header, hash-verified.
        List<int[]> matched = new ArrayList<>(); // {ordinal, start, end}
        for (ChunkHit hit : hits) {
            if (hit.ordinal() <= 0 || hit.ordinal() >= chunks.size()) continue;
            AdrChunk chunk = chunks.get(hit.ordinal());
            if (chunk.ordinal() != hit.ordinal() || !chunk.chunkHash().equals(hit.chunkHash())) continue;
            int start = Math.max(charOffset(bytes, chunk.startByte()), headerEnd);
            int end = charOffset(bytes, chunk.endByte());
            if (end <= start) continue;
            if (matched.stream().anyMatch(other -> other[0] == hit.ordinal())) continue;
            matched.add(new int[] {hit.ordinal(), start, end});
        }
        if (matched.isEmpty()) return Optional.empty();

        // Budget: header, then the best chunk first; separators are reserved before content.
        int remaining = limit - headerEnd;
        Map<Integer, Integer> allocation = new HashMap<>();
        List<int[]> documentOrder = new ArrayList<>(matched);
        documentOrder.sort(Comparator.comparingInt(range -> range[1]));
        for (int[] range : matched) {
            int separatorCost = separatorCost(range, headerEnd, allocation.isEmpty());
            int available = remaining - separatorCost;
            if (available < MIN_CHUNK_CHARACTERS) break;
            int length = Math.min(range[2] - range[1], available);
            allocation.put(range[0], length);
            remaining -= length + separatorCost;
        }
        if (allocation.isEmpty()) return Optional.empty();

        StringBuilder text = new StringBuilder(normalized.substring(0, headerEnd));
        List<CharRange> ranges = new ArrayList<>();
        ranges.add(new CharRange(0, headerEnd));
        List<Integer> ordinals = new ArrayList<>();
        int cursor = headerEnd;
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
     * Characters reserved for the separators that admitting {@code range} adds: for the first
     * range, one before it (unless adjacent to the header) and the trailing one; afterwards at most
     * one per range (counted conservatively).
     */
    private static int separatorCost(int[] range, int headerEnd, boolean first) {
        if (!first) return SEPARATOR.length();
        return (range[1] > headerEnd ? SEPARATOR.length() : 0) + SEPARATOR.length();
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
