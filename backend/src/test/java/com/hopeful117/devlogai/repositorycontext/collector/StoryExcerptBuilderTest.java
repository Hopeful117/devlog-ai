package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.retrieval.chunking.StoryMarkdownChunker;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.ChunkHit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class StoryExcerptBuilderTest {
    private static final Map<String, Double> TERMS = Map.of("ledger", 2.0, "parcel", 1.0);
    private static final String FILLER = "Neutral paragraph without any interest.\n\n".repeat(300);

    @ParameterizedTest
    @ValueSource(strings = {
            "# S\n\n## Status\n\nDONE\n", "# S\n\n## Statut\n\nCLOS\n", "# S\n\n**Status:** Accepted\n",
            "# S\n\n> **Status**: REFINEMENT\n", "# S\n\nStatut : implémentée\n", "# S\n\n## 1. Status and record\n\nX\n"})
    void recognizesTheStatusFormsUsedInTheRepository(String content) {
        assertThat(StoryExcerptBuilder.statesStatus(content)).isTrue();
    }

    @ParameterizedTest
    @ValueSource(strings = {"# S\n\n## Objective\n\nInsightStatus = AUTHORITY\n", "# S\n\nThe status is unknown.\n"})
    void doesNotInventAStatus(String content) {
        assertThat(StoryExcerptBuilder.statesStatus(content)).isFalse();
    }

    @Test
    void picksTheBestWindowInsideAChunkLargerThanTheBudget() {
        String section = "Neutral words.\n\n".repeat(200) + "The parcel ledger answer.\n\n" + "Neutral words.\n\n".repeat(100);
        String content = "# S\n\n**Status:** Done\n\n## Long\n\n" + section + "## Other\n\n" + FILLER;

        var excerpt = StoryExcerptBuilder.build(content, "0001", List.of(), TERMS, 1500).orElseThrow();

        assertThat(excerpt.text()).hasSizeLessThanOrEqualTo(1500)
                .startsWith("# S").contains("**Status:** Done", "The parcel ledger answer.");
        assertThat(excerpt.ranges()).allSatisfy(range -> assertThat(excerpt.text())
                .contains(content.substring(range.start(), range.end())));
    }

    @Test
    void respectsTheLimitWhateverTheSizeAndNeverSplitsAnEmoji() {
        String content = "# S\n\n## Status\n\n" + "😀".repeat(900) + "\n\n## Ledger\n\n" + "parcel 😀".repeat(3000);
        for (int limit = 900; limit < 1300; limit += 7) {
            int size = limit;
            StoryExcerptBuilder.build(content, "0001", List.of(), TERMS, limit).ifPresent(excerpt -> {
                assertThat(excerpt.text()).hasSizeLessThanOrEqualTo(size);
                assertThat(new String(excerpt.text().getBytes(java.nio.charset.StandardCharsets.UTF_8),
                        java.nio.charset.StandardCharsets.UTF_8)).isEqualTo(excerpt.text());
            });
        }
    }

    @Test
    void givesNoExcerptWithoutNeedOrWithoutMatch() {
        assertThat(StoryExcerptBuilder.build("# S\n\nledger\n", "0001", List.of(), TERMS, 1000)).isEmpty();
        assertThat(StoryExcerptBuilder.build("# S\n\n" + FILLER, "0001", List.of(), TERMS, 1000)).isEmpty();
    }

    /** Story 0313 AC-8: the matched chunk decides, even without a common word; a wrong hash is ignored. */
    @Test
    void verifiedChunkHitsComeBeforeLexicalPassages() {
        String content = "# Story 0001\n\n## Status\n\nAccepted\n\n## Words\n\nledger ledger ledger " + "x ".repeat(2500)
                + "\n\n## Meaning\n\nBookkeeping of money. " + "y ".repeat(2500) + "\n\n## Rest\n\n" + "z ".repeat(2500);
        var chunks = StoryMarkdownChunker.chunk("0001", content);
        var target = chunks.stream().filter(chunk -> chunk.embeddedText().contains("Bookkeeping")).findFirst().orElseThrow();
        List<ChunkHit> hit = List.of(new ChunkHit(target.ordinal(), target.chunkHash(), 0.2));

        var guided = StoryExcerptBuilder.build(content, "0001", hit, TERMS, 1500).orElseThrow();
        assertThat(guided.text()).contains("Accepted", "Bookkeeping").doesNotContain("ledger ledger");
        assertThat(guided.text().length()).isLessThanOrEqualTo(1500);
        assertThat(guided.chunkOrdinals()).contains(target.ordinal());
        guided.ranges().forEach(range ->
                assertThat(guided.text()).contains(content.substring(range.start(), range.end())));
        assertThat(StoryExcerptBuilder.build(content, "0001", hit, Map.of(), 1500)).isPresent();

        List<ChunkHit> stale = List.of(new ChunkHit(target.ordinal(), "0".repeat(64), 0.2));
        assertThat(StoryExcerptBuilder.build(content, "0001", stale, TERMS, 1500))
                .isEqualTo(StoryExcerptBuilder.build(content, "0001", List.of(), TERMS, 1500));
        assertThat(StoryExcerptBuilder.build(content, "0001", stale, Map.of(), 1500)).isEmpty();
    }
}
