package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunk;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.chunking.StoryMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Story 0311: bounded excerpt of a Story document found by a question.
 *
 * <p>A pure function of the pinned file, the matched chunk hits, the weighted question terms and the
 * character limit: the title, the stated status, the chunks matched by the semantic channel, best
 * first (Story 0313), then the passages of the best {@code story-markdown-v1} chunks by question
 * terms. A hit is used only when its ordinal and hash match the chunk recomputed from the file. A chunk larger than the remaining budget contributes its best window. Ranges are exact
 * character offsets in the line-ending-normalized file, and omitted parts are marked.
 */
final class StoryExcerptBuilder {
    static final int MAX_STATUS_CHARACTERS = 400;
    private static final int MAX_TITLE_CHARACTERS = 200;
    private static final int STATUS_LINE_SEARCH_LIMIT = 30;
    private static final Pattern HEADING = Pattern.compile("^ {0,3}#{1,3}[ \\t]+(.*)$", Pattern.MULTILINE);
    private static final Pattern STATUS_HEADING =
            Pattern.compile("^(?:\\d+\\.\\s*)?(?:Status|Statut)\\b.*", Pattern.CASE_INSENSITIVE);
    private static final Pattern STATUS_LINE =
            Pattern.compile("^\\s*>?\\s*\\**(?:Status|Statut)\\**\\s*:.*", Pattern.CASE_INSENSITIVE);

    private StoryExcerptBuilder() {
    }

    record Excerpt(String text, List<Integer> chunkOrdinals, List<CharRange> ranges) {
        Excerpt {
            chunkOrdinals = List.copyOf(chunkOrdinals);
            ranges = List.copyOf(ranges);
        }

        String reason() {
            return AdrExcerptBuilder.REASON_PREFIX + String.join(",",
                    chunkOrdinals.stream().map(String::valueOf).toList());
        }
    }

    /** Whether the file states a status, as a section or as a line near the top. */
    static boolean statesStatus(String content) {
        return content != null && statusRange(AdrMarkdownChunker.normalize(content)).isPresent();
    }

    static Optional<Excerpt> build(String content, String storyNumber, List<ChunkHit> hits,
                                   Map<String, Double> termWeights, int limit) {
        if (content == null || termWeights.isEmpty() && hits.isEmpty()) return Optional.empty();
        String normalized = AdrMarkdownChunker.normalize(content);
        if (normalized.length() <= limit) return Optional.empty();
        final List<DocumentChunk> chunks;
        try {
            chunks = StoryMarkdownChunker.chunk(storyNumber, normalized);
        } catch (RuntimeException invalid) {
            return Optional.empty();
        }

        List<CharRange> ranges = new ArrayList<>();
        ranges.add(new CharRange(0, safeCut(normalized, 0,
                Math.min(lineEnd(normalized, 0), MAX_TITLE_CHARACTERS))));
        statusRange(normalized).ifPresent(ranges::add);
        ranges = merge(ranges);

        byte[] bytes = normalized.getBytes(StandardCharsets.UTF_8);
        List<Passage> passages = new ArrayList<>();
        for (DocumentChunk chunk : chunks) {
            int start = charOffset(bytes, chunk.startByte());
            int end = charOffset(bytes, chunk.endByte());
            double score = score(normalized.substring(start, end), termWeights);
            int hitRank = hitRank(chunk, hits);
            if (score > 0 || hitRank < hits.size()) {
                passages.add(new Passage(chunk.ordinal(), start, end, score, hitRank));
            }
        }
        passages.sort(Comparator.comparingInt(Passage::hitRank)
                .thenComparing(Comparator.comparingDouble(Passage::score).reversed())
                .thenComparingInt(Passage::ordinal));

        List<Integer> ordinals = new ArrayList<>();
        for (Passage passage : passages) {
            int available = limit - render(normalized, ranges).length() - 2 * AdrExcerptBuilder.SEPARATOR.length();
            if (available < AdrExcerptBuilder.MIN_CHUNK_CHARACTERS) break;
            ranges = new ArrayList<>(ranges);
            ranges.add(window(normalized, passage, termWeights, available));
            ranges = merge(ranges);
            ordinals.add(passage.ordinal());
        }
        if (ordinals.isEmpty()) return Optional.empty();
        String text = render(normalized, ranges);
        if (text.length() > limit) return Optional.empty();
        ordinals.sort(Comparator.naturalOrder());
        return Optional.of(new Excerpt(text, ordinals, ranges));
    }

    private record Passage(int ordinal, int start, int end, double score, int hitRank) { }

    /** Position of the chunk among the verified hits, or the number of hits when it is not one. */
    private static int hitRank(DocumentChunk chunk, List<ChunkHit> hits) {
        for (int rank = 0; rank < hits.size(); rank++) {
            ChunkHit hit = hits.get(rank);
            if (hit.ordinal() == chunk.ordinal() && hit.chunkHash().equals(chunk.chunkHash())) return rank;
        }
        return hits.size();
    }

    /** The whole passage when it fits, else the paragraph-aligned window with the best score. */
    private static CharRange window(String text, Passage passage, Map<String, Double> weights, int available) {
        if (passage.end() - passage.start() <= available) return new CharRange(passage.start(), passage.end());
        CharRange best = null;
        double bestScore = -1;
        int start = passage.start();
        while (start < passage.end()) {
            int end = safeCut(text, start, Math.min(passage.end(), start + available));
            double score = score(text.substring(start, end), weights);
            if (score > bestScore) {
                best = new CharRange(start, end);
                bestScore = score;
            }
            int next = text.indexOf("\n\n", start);
            if (next < 0 || end == passage.end()) break;
            start = next + 2;
        }
        return best;
    }

    /** {@code limit}, or the last line end in the second half of the window, never inside a surrogate pair. */
    private static int safeCut(String text, int start, int limit) {
        if (limit >= text.length() || text.charAt(limit - 1) == '\n') return limit;
        int newline = text.lastIndexOf('\n', limit - 1);
        if (newline > start + (limit - start) / 2) return newline + 1;
        return Character.isHighSurrogate(text.charAt(limit - 1)) ? limit - 1 : limit;
    }

    private static double score(String passage, Map<String, Double> weights) {
        Map<String, Integer> frequencies = StoryDocumentDiscoveryIndex.termFrequencies(passage);
        double score = 0;
        for (Map.Entry<String, Double> weight : weights.entrySet()) {
            Integer frequency = frequencies.get(weight.getKey());
            if (frequency != null) score += weight.getValue() * (1.0 + Math.log(frequency));
        }
        return score;
    }

    private static Optional<CharRange> statusRange(String text) {
        Matcher heading = HEADING.matcher(text);
        int statusStart = -1;
        while (heading.find()) {
            if (statusStart >= 0) return Optional.of(bounded(text, statusStart, heading.start()));
            if (STATUS_HEADING.matcher(heading.group(1).trim()).matches()) statusStart = heading.start();
        }
        if (statusStart >= 0) return Optional.of(bounded(text, statusStart, text.length()));
        int offset = 0;
        for (int line = 0; line < STATUS_LINE_SEARCH_LIMIT && offset < text.length(); line++) {
            int end = lineEnd(text, offset);
            if (STATUS_LINE.matcher(text.substring(offset, end).stripTrailing()).matches()) {
                int paragraph = text.indexOf("\n\n", offset);
                return Optional.of(bounded(text, offset, paragraph < 0 ? text.length() : paragraph + 1));
            }
            offset = end;
        }
        return Optional.empty();
    }

    private static CharRange bounded(String text, int start, int end) {
        return new CharRange(start, safeCut(text, start, Math.min(end, start + MAX_STATUS_CHARACTERS)));
    }

    private static int lineEnd(String text, int from) {
        int newline = text.indexOf('\n', from);
        return newline < 0 ? text.length() : newline + 1;
    }

    private static List<CharRange> merge(List<CharRange> ranges) {
        List<CharRange> sorted = new ArrayList<>(ranges);
        sorted.sort(Comparator.comparingInt(CharRange::start));
        List<CharRange> merged = new ArrayList<>();
        for (CharRange range : sorted) {
            if (!merged.isEmpty() && range.start() <= merged.getLast().end()) {
                CharRange last = merged.removeLast();
                merged.add(new CharRange(last.start(), Math.max(last.end(), range.end())));
            } else {
                merged.add(range);
            }
        }
        return merged;
    }

    private static String render(String text, List<CharRange> ranges) {
        StringBuilder result = new StringBuilder();
        int cursor = 0;
        for (CharRange range : ranges) {
            if (range.start() > cursor) result.append(AdrExcerptBuilder.SEPARATOR);
            result.append(text, range.start(), range.end());
            cursor = range.end();
        }
        if (cursor < text.length()) result.append(AdrExcerptBuilder.SEPARATOR);
        return result.toString();
    }

    private static int charOffset(byte[] bytes, int byteOffset) {
        return new String(bytes, 0, Math.min(byteOffset, bytes.length), StandardCharsets.UTF_8).length();
    }
}
