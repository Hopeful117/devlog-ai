package com.hopeful117.devlogai.projectfreshness;

import org.junit.jupiter.api.Test;

import java.util.Arrays;
import java.util.EnumSet;
import java.util.List;
import java.util.Set;

import static com.hopeful117.devlogai.projectfreshness.FreshnessDelay.ADR_INDEX;
import static com.hopeful117.devlogai.projectfreshness.FreshnessDelay.ANALYSIS;
import static com.hopeful117.devlogai.projectfreshness.FreshnessDelay.IMPORT;
import static com.hopeful117.devlogai.projectfreshness.FreshnessDelay.OBSERVATION;
import static org.junit.jupiter.api.Assertions.*;

class ProjectFreshnessClassifierTest {
    private static final String A = "a".repeat(40);
    private static final String B = "b".repeat(40);
    private final ProjectFreshnessClassifier classifier = new ProjectFreshnessClassifier();

    /** Every combination of delays: only an empty list is current, and the list is always complete. */
    @Test
    void shouldFollowOneRuleForEveryCombinationOfDelays() {
        for (int mask = 0; mask < 16; mask++) {
            Set<FreshnessDelay> expected = EnumSet.noneOf(FreshnessDelay.class);
            for (FreshnessDelay delay : FreshnessDelay.values()) {
                if ((mask >> delay.ordinal() & 1) == 1) expected.add(delay);
            }
            Set<FreshnessDelay> others = EnumSet.noneOf(FreshnessDelay.class);
            others.addAll(expected);
            others.removeAll(List.of(IMPORT, ANALYSIS));
            boolean importLate = expected.contains(IMPORT);
            boolean analysisLate = expected.contains(ANALYSIS);

            var actual = classifier.classify(true, A, analysisLate ? B : A, importLate ? B : A, others);

            assertEquals(List.copyOf(expected), actual.behind());
            assertEquals(expected.isEmpty() ? ProjectFreshnessStatus.CURRENT
                    : importLate && analysisLate ? ProjectFreshnessStatus.STALE
                    : ProjectFreshnessStatus.PARTIALLY_FRESH, actual.status(), expected.toString());
            assertEquals(analysisLate ? ProjectRefreshGuidance.REFRESH_RECOMMENDED
                    : ProjectRefreshGuidance.REFRESH_NOT_NEEDED, actual.guidance());
        }
    }

    @Test
    void shouldNeverCallAMissingImportCurrent() {
        var classification = classifier.classify(true, A, A, null);
        assertEquals(ProjectFreshnessStatus.PARTIALLY_FRESH, classification.status());
        assertEquals(List.of(IMPORT), classification.behind());
    }

    @Test
    void shouldCompareRevisionsWithoutCase() {
        assertEquals(ProjectFreshnessStatus.CURRENT, classifier.classify(true, A.toUpperCase(), A, A).status());
    }

    @Test
    void shouldReportTheAbsenceOfAnAnalysisBeforeAnyDelay() {
        var classification = classifier.classify(false, A, null, B, Set.of(ADR_INDEX));
        assertEquals(ProjectFreshnessStatus.NO_BASELINE, classification.status());
        assertEquals(ProjectRefreshGuidance.ESTABLISH_BASELINE, classification.guidance());
        assertEquals(List.of(IMPORT, ANALYSIS, ADR_INDEX), classification.behind());
    }

    @Test
    void shouldReportAnUnreadableRevisionAsUnknown() {
        for (String unreadable : Arrays.asList("short", null)) {
            assertEquals(ProjectFreshnessStatus.UNKNOWN, classifier.classify(true, A, unreadable, A).status());
            assertEquals(ProjectFreshnessStatus.UNKNOWN,
                    classifier.classify(true, unreadable, A, A, Set.of(OBSERVATION)).status());
        }
    }

    @Test
    void shouldAcceptCompleteSha256ButRejectAbbreviations() {
        assertTrue(GitCommitIdentity.normalize("C".repeat(64)).isPresent());
        assertTrue(GitCommitIdentity.normalize("abc123").isEmpty());
        assertTrue(GitCommitIdentity.normalize(null).isEmpty());
    }
}
