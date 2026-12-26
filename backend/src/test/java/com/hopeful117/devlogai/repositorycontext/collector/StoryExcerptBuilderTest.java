package com.hopeful117.devlogai.repositorycontext.collector;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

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

        var excerpt = StoryExcerptBuilder.build(content, "0001", TERMS, 1500).orElseThrow();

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
            StoryExcerptBuilder.build(content, "0001", TERMS, limit).ifPresent(excerpt -> {
                assertThat(excerpt.text()).hasSizeLessThanOrEqualTo(size);
                assertThat(new String(excerpt.text().getBytes(java.nio.charset.StandardCharsets.UTF_8),
                        java.nio.charset.StandardCharsets.UTF_8)).isEqualTo(excerpt.text());
            });
        }
    }

    @Test
    void givesNoExcerptWithoutNeedOrWithoutMatch() {
        assertThat(StoryExcerptBuilder.build("# S\n\nledger\n", "0001", TERMS, 1000)).isEmpty();
        assertThat(StoryExcerptBuilder.build("# S\n\n" + FILLER, "0001", TERMS, 1000)).isEmpty();
    }
}
