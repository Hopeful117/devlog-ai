package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunk;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class AdrExcerptBuilderTest {

    /** Five sections of ~3,000 characters: several chunks, the last one far beyond a 5,000 prefix. */
    static String adr() {
        StringBuilder text = new StringBuilder("# ADR-900 — Excerpts\n\n## Status\n\nAccepted\n\n## Date\n\n2026-12-02\n\n");
        for (String section : List.of("Context", "Problem", "Decision", "Consequences", "Amendment D9")) {
            text.append("## ").append(section).append("\n\n");
            for (int line = 0; line < 30; line++) {
                text.append(section.toLowerCase()).append(" line ").append(line).append(" ").append("x".repeat(80)).append('\n');
            }
            text.append('\n');
        }
        return text.toString();
    }

    static int chars(String content, int byteOffset) {
        return new String(content.getBytes(java.nio.charset.StandardCharsets.UTF_8), 0, byteOffset,
                java.nio.charset.StandardCharsets.UTF_8).length();
    }

    static ChunkHit hit(List<DocumentChunk> chunks, int ordinal, double distance) {
        return new ChunkHit(ordinal, chunks.get(ordinal).chunkHash(), distance);
    }

    @Test
    void excerptHoldsTheStatusHeaderAndTheMatchedLateChunkWithinTheLimit() {
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;

        var excerpt = AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, last, 0.2)), 5000).orElseThrow();

        assertThat(excerpt.text().length()).isLessThanOrEqualTo(5000);
        assertThat(excerpt.text()).startsWith("# ADR-900 — Excerpts").contains("## Status\n\nAccepted");
        assertThat(excerpt.text()).contains("## Amendment D9").contains(AdrExcerptBuilder.SEPARATOR.strip());
        assertThat(excerpt.text()).doesNotContain("## Context");
        assertThat(excerpt.chunkOrdinals()).containsExactly(last);
        assertThat(excerpt.reason()).isEqualTo("EXCERPT:chunks=" + last);
        CharRange header = excerpt.ranges().getFirst();
        assertThat(header.start()).isZero();
        assertThat(content.substring(header.start(), header.end())).contains("## Status").doesNotContain("## Date");
        CharRange matched = excerpt.ranges().get(1);
        assertThat(excerpt.text()).contains(content.substring(matched.start(), matched.end()));
    }

    @Test
    void chunksAreEmittedInDocumentOrderAndTheBestOneIsServedFirst() {
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;

        var excerpt = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.1), hit(chunks, 1, 0.3)), 5000).orElseThrow();

        assertThat(excerpt.chunkOrdinals()).containsExactly(1, last);
        assertThat(excerpt.ranges().get(1).start()).isLessThan(excerpt.ranges().get(2).start());
        // The best chunk got its full range before the second one was cut to what remained.
        DocumentChunk best = chunks.get(last);
        assertThat(excerpt.ranges().get(2).end() - excerpt.ranges().get(2).start())
                .isEqualTo(best.endByte() - best.startByte());
        assertThat(excerpt.text().length()).isLessThanOrEqualTo(5000);
    }

    @Test
    void hashMismatchOrFirstChunkOrShortDocumentKeepsThePrefix() {
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;

        assertThat(AdrExcerptBuilder.build(content, "900",
                List.of(new ChunkHit(last, "0".repeat(64), 0.2)), 5000)).isEmpty();
        // Story 0277 D1: chunk 0 alone, or chunk 0 filling the whole limit, is plain prefix admission.
        assertThat(AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, 0, 0.1)), 5000)).isEmpty();
        int chunkZeroChars = chars(content, chunks.getFirst().endByte());
        assertThat(AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, 0, 0.1), hit(chunks, last, 0.2)), chunkZeroChars + 100)).isEmpty();
        assertThat(AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, last, 0.2)), content.length()))
                .isEmpty();
        assertThat(AdrExcerptBuilder.build(content, "900", List.of(), 5000)).isEmpty();
        assertThat(AdrExcerptBuilder.build(content, "900", List.of(new ChunkHit(99, "x", 0.1)), 5000)).isEmpty();
    }

    @Test
    void chunkZeroHitServesThePrefixFirstThenTheOtherChunk() {  // Story 0277 D1, AC1
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        int chunkZeroEnd = chars(content, chunks.getFirst().endByte());

        // The later chunk is the best hit, chunk 0 the second one (Story 0276 V05 shape).
        var excerpt = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.29), hit(chunks, 0, 0.30)), 5000).orElseThrow();

        assertThat(excerpt.ranges().getFirst()).isEqualTo(new CharRange(0, chunkZeroEnd));
        assertThat(excerpt.text()).startsWith(content.substring(0, chunkZeroEnd));
        assertThat(excerpt.text()).contains("## Context").contains("## Amendment D9");
        assertThat(excerpt.chunkOrdinals()).containsExactly(0, last);
        assertThat(excerpt.reason()).isEqualTo("EXCERPT:chunks=0," + last);
        assertThat(excerpt.text().length()).isLessThanOrEqualTo(5000);
        // The later chunk only gets what the prefix left.
        CharRange later = excerpt.ranges().get(1);
        assertThat(later.end() - later.start()).isLessThan(chunks.get(last).endByte() - chunks.get(last).startByte());
    }

    @Test
    void chunkZeroWithAnInvalidHashIsIgnoredAndTheStory0276ExcerptApplies() {  // Story 0277 D1, AC2
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;

        var withBadZero = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.2), new ChunkHit(0, "0".repeat(64), 0.21)), 5000).orElseThrow();
        var withoutZero = AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, last, 0.2)), 5000)
                .orElseThrow();

        assertThat(withBadZero).isEqualTo(withoutZero);
    }

    @Test
    void multibyteContentIsCutOnTheChunkerByteOffsets() {
        String content = adr().replace("x".repeat(80), "é".repeat(40) + "→".repeat(40));
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;

        var excerpt = AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, last, 0.2)), 5000).orElseThrow();

        CharRange matched = excerpt.ranges().get(1);
        byte[] bytes = content.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        int expectedStart = new String(bytes, 0, chunks.get(last).startByte(),
                java.nio.charset.StandardCharsets.UTF_8).length();
        assertThat(matched.start()).isEqualTo(expectedStart);
        assertThat(excerpt.text()).contains(content.substring(matched.start(), matched.end()));
        assertThat(excerpt.text()).doesNotContain("\uFFFD");
    }

    @Test
    void crlfContentIsNormalizedLikeTheChunker() {
        String content = adr().replace("\n", "\r\n");
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", AdrMarkdownChunker.normalize(content));
        int last = chunks.size() - 1;

        var excerpt = AdrExcerptBuilder.build(content, "900", List.of(hit(chunks, last, 0.2)), 5000);

        assertThat(excerpt).isPresent();
        assertThat(excerpt.get().text()).doesNotContain("\r").contains("## Amendment D9");
    }

    @Test
    void headerIsBoundedAndFallsBackToTheTitleBlockWithoutStatus() {
        assertThat(AdrExcerptBuilder.headerEnd("# T\n\n## 2. Status\n\nAccepted\n\n## 3. Date\n"))
                .isEqualTo("# T\n\n## 2. Status\n\nAccepted\n\n".length());
        assertThat(AdrExcerptBuilder.headerEnd("# T\n\nintro\n\n## Context\n")).isEqualTo("# T\n\nintro\n\n".length());
        assertThat(AdrExcerptBuilder.headerEnd("# T\n\n## Status\n\n" + "s".repeat(2000) + "\n## Next\n"))
                .isEqualTo(AdrExcerptBuilder.MAX_HEADER_CHARACTERS);
    }

    // Story 0279 D1 -------------------------------------------------------------------------------

    @Test
    void bestChunkIsServedFirstWhenChunkZeroIsSecondAndNotNearTied() {  // Story 0279 AC1
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        int header = AdrExcerptBuilder.headerEnd(content);
        int chunkZeroEnd = chars(content, chunks.getFirst().endByte());
        int lastStart = chars(content, chunks.get(last).startByte());
        int lastEnd = chars(content, chunks.get(last).endByte());

        var excerpt = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.29), hit(chunks, 0, 0.33)), 5000, 0.007).orElseThrow();

        // The best chunk is whole; the remainder extends the header toward the end of chunk 0.
        assertThat(excerpt.ranges().getLast()).isEqualTo(new CharRange(lastStart, lastEnd));
        CharRange opening = excerpt.ranges().getFirst();
        assertThat(opening.start()).isZero();
        assertThat(opening.end()).isGreaterThan(header).isLessThanOrEqualTo(chunkZeroEnd);
        assertThat(excerpt.chunkOrdinals()).containsExactly(0, last);
        assertThat(excerpt.reason()).isEqualTo("EXCERPT:chunks=0," + last);
        assertThat(excerpt.text()).startsWith(content.substring(0, opening.end()))
                .contains(content.substring(lastStart, lastEnd));
        assertThat(excerpt.text().length()).isLessThanOrEqualTo(5000);
        // Story 0277 D1 would have cut the best chunk.
        var prefixFirst = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.29), hit(chunks, 0, 0.33)), 5000).orElseThrow();
        CharRange cut = prefixFirst.ranges().getLast();
        assertThat(cut.end() - cut.start()).isLessThan(lastEnd - lastStart);
    }

    @Test
    void nearTiedChunkZeroKeepsTheStory0277PrefixFirstExcerpt() {  // Story 0279 AC2
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        List<ChunkHit> hits = List.of(hit(chunks, last, 0.290), hit(chunks, 0, 0.296));

        assertThat(AdrExcerptBuilder.build(content, "900", hits, 5000, 0.007))
                .isEqualTo(AdrExcerptBuilder.build(content, "900", hits, 5000));
        // Exactly at the threshold still counts as near-tied.
        List<ChunkHit> atThreshold = List.of(hit(chunks, last, 0.25), hit(chunks, 0, 0.5));
        assertThat(AdrExcerptBuilder.build(content, "900", atThreshold, 5000, 0.25))
                .isEqualTo(AdrExcerptBuilder.build(content, "900", atThreshold, 5000));
    }

    @Test
    void chunkZeroFirstOrAbsentIsUnchanged() {  // Story 0279 AC3
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        List<ChunkHit> zeroFirst = List.of(hit(chunks, 0, 0.20), hit(chunks, last, 0.40));
        List<ChunkHit> noZero = List.of(hit(chunks, last, 0.20), hit(chunks, 1, 0.40));

        assertThat(AdrExcerptBuilder.build(content, "900", zeroFirst, 5000, 0.007))
                .isEqualTo(AdrExcerptBuilder.build(content, "900", zeroFirst, 5000));
        assertThat(AdrExcerptBuilder.build(content, "900", noZero, 5000, 0.007))
                .isEqualTo(AdrExcerptBuilder.build(content, "900", noZero, 5000));
    }

    @Test
    void negativeThresholdRestoresStory0277() {  // Story 0279 AC4
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        List<ChunkHit> hits = List.of(hit(chunks, last, 0.20), hit(chunks, 0, 0.40));

        assertThat(AdrExcerptBuilder.build(content, "900", hits, 5000, AdrExcerptBuilder.DISABLED_NEAR_TIE))
                .isEqualTo(AdrExcerptBuilder.build(content, "900", hits, 5000));
    }

    @Test
    void tightLimitServesTheHeaderAndTheCutBestChunkWithoutPrefixExtension() {
        String content = adr();
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", content);
        int last = chunks.size() - 1;
        int header = AdrExcerptBuilder.headerEnd(content);
        int limit = header + 1500;

        var excerpt = AdrExcerptBuilder.build(content, "900",
                List.of(hit(chunks, last, 0.20), hit(chunks, 0, 0.40)), limit, 0.007).orElseThrow();

        assertThat(excerpt.ranges().getFirst()).isEqualTo(new CharRange(0, header));
        assertThat(excerpt.chunkOrdinals()).containsExactly(last);
        assertThat(excerpt.text().length()).isLessThanOrEqualTo(limit);
    }
}
