package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.followup.SourceFollowUp.Action;
import com.hopeful117.devlogai.followup.SourceFollowUp.State;
import com.hopeful117.devlogai.followup.SourceFollowUp.Step;
import com.hopeful117.devlogai.followup.SourceFollowUp.StepName;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectfreshness.FreshnessDelay;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJob;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobRepository;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** States that depend on configuration; the others are covered with real Git and PostgreSQL. */
class RepositoryFollowUpServiceTest {

    private static final Instant NOW = Instant.parse("2026-12-28T00:00:00Z");
    private static final String OLD = "a".repeat(40);
    private static final String NEW = "b".repeat(40);

    private final SourceRepository sources = mock(SourceRepository.class);
    private final ProjectFreshnessService freshness = mock(ProjectFreshnessService.class);
    private final RepositoryObservationFailures observations = mock(RepositoryObservationFailures.class);
    private final RepositorySyncJobRepository jobs = mock(RepositorySyncJobRepository.class);
    private final RetrievalCorpusGenerationRepository generations = mock(RetrievalCorpusGenerationRepository.class);
    private final RetrievalIndexingQueueRepository queue = mock(RetrievalIndexingQueueRepository.class);
    private final VectorSpaceIdentityResolver vectorSpace = mock(VectorSpaceIdentityResolver.class);
    private final EmbeddingQuotaScopeService quota = mock(EmbeddingQuotaScopeService.class);
    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private final Project project = Project.builder().id(projectId).status(ProjectStatus.ACTIVE).build();

    @BeforeEach
    void source() {
        when(sources.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId)).thenReturn(List.of(
                Source.builder().id(sourceId).name("repo").type(SourceType.GIT_REPOSITORY).active(true)
                        .project(project).build()));
        when(vectorSpace.expectedKey()).thenReturn(Optional.of("space"));
        revisions(NEW, OLD);
    }

    @Test
    void withoutTheDetectorAnImportFailureNeedsAPersonButAnIndexStillRetries() {
        when(jobs.findTopByProjectIdAndSourceIdOrderByCreatedAtDesc(projectId, sourceId)).thenReturn(Optional.of(
                RepositorySyncJob.builder().status(RepositorySyncJob.SyncStatus.FAILED).fromRevision(OLD).toRevision(NEW)
                        .failureCode(FollowUpCode.INTERNAL).attempt(1).nextAttemptAt(NOW.plusSeconds(300)).build()));
        failedIndex();

        assertThat(step(false, false, StepName.OBSERVE)).isEqualTo(Step.of(StepName.OBSERVE, State.DISABLED));
        Step disabled = step(false, false, StepName.IMPORT);
        assertThat(disabled.state()).isEqualTo(State.ATTENTION);
        assertThat(disabled.action()).isEqualTo(Action.IMPORT_AGAIN);
        assertThat(disabled.nextAttemptAt()).isNull();
        assertThat(step(false, false, StepName.ADR_INDEX).state()).isEqualTo(State.RETRYING);
        assertThat(step(true, false, StepName.IMPORT).state()).isEqualTo(State.RETRYING);
    }

    @Test
    void recoverySafeModeAnnouncesNoAttempt() {
        failedIndex();
        assertThat(step(true, true, StepName.OBSERVE).state()).isEqualTo(State.DISABLED);
        assertThat(step(true, true, StepName.ADR_INDEX).nextAttemptAt()).isNull();
        assertThat(step(true, true, StepName.ADR_INDEX).state()).isEqualTo(State.ATTENTION);
    }

    @Test
    void lateImportWithoutFailureWaitsForTheDetectorOrForAPerson() {
        assertThat(step(true, false, StepName.IMPORT).state()).isEqualTo(State.WAITING);
        assertThat(step(false, false, StepName.IMPORT)).isEqualTo(Step.of(StepName.IMPORT, State.ATTENTION,
                FollowUpCode.IMPORT_NEEDED, Action.IMPORT_AGAIN));
        revisions(NEW, NEW);
        assertThat(step(false, false, StepName.IMPORT).state()).isEqualTo(State.OK);
    }

    @Test
    void indexSaysWhatItWaitsFor() {
        assertThat(step(true, false, StepName.ADR_INDEX).code()).isEqualTo(FollowUpCode.INDEX_NOT_STARTED);

        UUID generation = candidate("IN_PROGRESS");
        assertThat(step(true, false, StepName.ADR_INDEX).state()).isEqualTo(State.RUNNING);
        when(queue.findWaitingReason(generation)).thenReturn(Optional.of("EMBEDDING_QUOTA_SUSPENDED"));
        assertThat(step(true, false, StepName.ADR_INDEX).state()).isEqualTo(State.WAITING);
        when(quota.manualResumeRequired()).thenReturn(true);
        assertThat(step(true, false, StepName.ADR_INDEX).state()).isEqualTo(State.ATTENTION);
        when(queue.findWaitingReason(generation)).thenReturn(Optional.of("EMBEDDING_PROVIDER_NOT_CONFIGURED"));
        assertThat(step(true, false, StepName.ADR_INDEX).action()).isEqualTo(Action.CHECK_CONFIGURATION);

        when(vectorSpace.expectedKey()).thenReturn(Optional.empty());
        assertThat(step(true, false, StepName.ADR_INDEX).code()).isEqualTo(FollowUpCode.EMBEDDING_NOT_CONFIGURED);
    }

    @Test
    void indexIsUpToDateOnlyWhenTheFreshnessStateSaysSo() {
        when(generations.findActive(projectId, sourceId, DocumentCorpus.ADR)).thenReturn(Optional.of(
                RetrievalCorpusGeneration.builder().targetRevision(OLD).build()));
        assertThat(step(true, false, StepName.ADR_INDEX)).isEqualTo(Step.of(StepName.ADR_INDEX, State.WAITING));

        revisions(NEW, NEW);
        assertThat(step(true, false, StepName.ADR_INDEX).code()).isEqualTo(FollowUpCode.INDEX_NOT_STARTED);

        revisions(NEW, NEW, false);
        assertThat(step(true, false, StepName.ADR_INDEX).state()).isEqualTo(State.OK);
    }

    private void failedIndex() {
        candidate("INCOMPLETE");
    }

    private UUID candidate(String status) {
        UUID id = UUID.randomUUID();
        when(generations.findCandidate(projectId, sourceId, DocumentCorpus.ADR)).thenReturn(Optional.of(
                RetrievalCorpusGeneration.builder().generationId(id).status(status).attempt(1)
                        .failureCode(FollowUpCode.INTERNAL).nextAttemptAt(NOW.plusSeconds(300)).build()));
        return id;
    }

    private void revisions(String observed, String ingested) {
        revisions(observed, ingested, true);
    }

    private void revisions(String observed, String ingested, boolean indexLate) {
        when(freshness.latest(projectId, sourceId)).thenReturn(Optional.of(new ProjectFreshnessResponse("v", null,
                projectId, new ProjectFreshnessResponse.Source(sourceId, "repo", "main", "origin/main", observed, ingested),
                NOW, null, null, null, null,
                indexLate ? List.of(FreshnessDelay.ADR_INDEX) : List.of())));
    }

    private Step step(boolean observes, boolean safeMode, StepName name) {
        return new RepositoryFollowUpService(sources, freshness, observations, jobs, generations, queue, vectorSpace,
                quota, Clock.fixed(NOW, ZoneOffset.UTC), new AdrIndexingTriggerProperties(true, false),
                observes, Duration.ofMinutes(5), safeMode).followUps(projectId).getFirst().steps().stream()
                .filter(step -> step.step() == name).findFirst().orElseThrow();
    }
}
