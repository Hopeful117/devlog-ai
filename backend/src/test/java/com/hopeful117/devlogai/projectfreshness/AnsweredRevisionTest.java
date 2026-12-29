package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AnsweredRevisionTest {

    private static final String HEAD = "a".repeat(40);
    private static final String OTHER = "b".repeat(40);

    @Test
    void anAnswerForARequestedRevisionKeepsTheProjectState() {
        for (String source : List.of(RepositoryRevisionScope.SOURCE_REQUESTED,
                RepositoryRevisionScope.SOURCE_STORY_TARGET, RepositoryRevisionScope.SOURCE_ANALYSIS_TARGET)) {
            assertThat(AnsweredRevision.state(current(), scoped(OTHER, source))).isEqualTo(current());
        }
        assertThat(AnsweredRevision.of(scoped(OTHER, RepositoryRevisionScope.SOURCE_REQUESTED))).isEqualTo(OTHER);
    }

    @Test
    void readingAnotherHeadThanTheRecordedOneIsNotCurrent() {
        assertThat(AnsweredRevision.state(current(), head(HEAD))).isEqualTo(current());

        var late = AnsweredRevision.state(current(), head(OTHER));
        assertThat(late.status()).isEqualTo(ProjectFreshnessStatus.PARTIALLY_FRESH);
        assertThat(late.behind()).containsExactly(FreshnessDelay.OBSERVATION);
        assertThat(late.checkedSources().getFirst().source().currentRevision()).isEqualTo(HEAD);
    }

    private static final UUID ID = UUID.randomUUID();

    private static ProjectFreshnessSummary current() {
        return new ProjectFreshnessSummary(ProjectFreshnessSummary.PROJECTION_VERSION, ID, List.of(
                new ProjectFreshnessResponse(ProjectFreshnessResponse.PROJECTION_VERSION, ID, ID,
                        new ProjectFreshnessResponse.Source(ID, "repo", "main", "origin/main", HEAD, HEAD),
                        Instant.EPOCH, ProjectFreshnessStatus.CURRENT, ProjectRefreshGuidance.REFRESH_NOT_NEEDED,
                        new ProjectFreshnessResponse.Baseline(ID, Instant.EPOCH, HEAD), null)), 0, false);
    }

    private static RepositoryContext head(String revision) {
        return scoped(revision, RepositoryRevisionScope.SOURCE_CURRENT_REVISION);
    }

    private static RepositoryContext scoped(String revision, String source) {
        RepositoryContext context = mock(RepositoryContext.class);
        when(context.revisionScope()).thenReturn(new RepositoryRevisionScope(ID, ID, revision, null, source));
        return context;
    }
}
