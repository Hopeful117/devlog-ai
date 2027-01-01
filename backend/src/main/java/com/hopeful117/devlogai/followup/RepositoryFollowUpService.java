package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.followup.SourceFollowUp.Action;
import com.hopeful117.devlogai.followup.SourceFollowUp.State;
import com.hopeful117.devlogai.followup.SourceFollowUp.Step;
import com.hopeful117.devlogai.followup.SourceFollowUp.StepName;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectfreshness.FreshnessDelay;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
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
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/** Explains where each followed repository stands. Read-only: it never starts, retries or repairs a step. */
@Service
public class RepositoryFollowUpService {

    /** Same limit as the freshness summary. */
    private static final int MAX_SOURCES = 10;

    private final SourceRepository sources;
    private final ProjectFreshnessService freshness;
    private final RepositoryObservationFailures observationFailures;
    private final RepositorySyncJobRepository syncJobs;
    private final RetrievalCorpusGenerationRepository generations;
    private final RetrievalIndexingQueueRepository queue;
    private final VectorSpaceIdentityResolver vectorSpace;
    private final EmbeddingQuotaScopeService quota;
    private final Clock clock;
    private final boolean observes;
    private final Duration observationInterval;
    private final boolean indexes;
    private final boolean safeMode;

    public RepositoryFollowUpService(SourceRepository sources, ProjectFreshnessService freshness,
            RepositoryObservationFailures observationFailures, RepositorySyncJobRepository syncJobs,
            RetrievalCorpusGenerationRepository generations, RetrievalIndexingQueueRepository queue,
            VectorSpaceIdentityResolver vectorSpace, EmbeddingQuotaScopeService quota, Clock clock,
            AdrIndexingTriggerProperties adrIndexing,
            @Value("${devlog.repository-observation.enabled:false}") boolean observationEnabled,
            @Value("${devlog.repository-observation.interval:300s}") Duration observationInterval,
            @Value("${devlog.recovery.safe-mode:false}") boolean safeMode) {
        this.sources = sources;
        this.freshness = freshness;
        this.observationFailures = observationFailures;
        this.syncJobs = syncJobs;
        this.generations = generations;
        this.queue = queue;
        this.vectorSpace = vectorSpace;
        this.quota = quota;
        this.clock = clock;
        this.observes = observationEnabled && !safeMode;
        this.observationInterval = observationInterval;
        this.indexes = adrIndexing.enabled();
        this.safeMode = safeMode;
    }

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    @Transactional(readOnly = true)
    public List<SourceFollowUp> followUps(UUID projectId) {
        return sources.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId).stream()
                .filter(source -> source.getType() == SourceType.GIT_REPOSITORY)
                // Nothing follows an archived project, so nothing about it can need attention (ADR-095 D5).
                .filter(source -> source.getProject().getStatus() != ProjectStatus.ARCHIVED)
                .limit(MAX_SOURCES)
                .map(source -> followUp(projectId, source))
                .toList();
    }

    private SourceFollowUp followUp(UUID projectId, Source source) {
        ProjectFreshnessResponse state = freshness.latest(projectId, source.getId()).orElse(null);
        ProjectFreshnessResponse.Source revisions = state == null ? null : state.source();
        String observed = revisions == null ? null : revisions.currentRevision();
        String ingested = revisions == null ? null : revisions.ingestedRevision();
        return new SourceFollowUp(source.getId(), source.getName(), List.of(
                observation(source.getId(), observed),
                imported(projectId, source.getId(), observed, ingested),
                adrIndex(projectId, source.getId(), observed, ingested,
                        state != null && !state.behind().contains(FreshnessDelay.ADR_INDEX))));
    }

    private Step observation(UUID sourceId, String observed) {
        if (!observes) return Step.of(StepName.OBSERVE, State.DISABLED);
        return observationFailures.find(sourceId).map(failure -> {
            return failed(StepName.OBSERVE, failure.code(), failure.since(), failure.attempts(),
                    failure.lastFailedAt().plus(observationInterval), failure.needsAttention(clock.instant()));
        }).orElseGet(() -> Step.of(StepName.OBSERVE, observed == null ? State.WAITING : State.OK));
    }

    private Step imported(UUID projectId, UUID sourceId, String observed, String ingested) {
        if (ingested != null && ingested.equalsIgnoreCase(observed)) return Step.of(StepName.IMPORT, State.OK);
        RepositorySyncJob last = syncJobs
                .findTopByProjectIdAndSourceIdOrderByCreatedAtDesc(projectId, sourceId).orElse(null);
        if (last != null && (last.isPending() || last.isRunning()) && !safeMode) {
            return Step.of(StepName.IMPORT, State.RUNNING);
        }
        if (last != null && last.failedFrom(ingested)) {
            FollowUpCode code = known(last.getFailureCode());
            // Without the detector nothing creates the next job.
            Instant next = observes ? last.getNextAttemptAt() : null;
            return failed(StepName.IMPORT, code,
                    syncJobs.findFailingSince(sourceId, ingested == null ? "" : ingested),
                    Math.max(1, last.getAttempt()), next,
                    next == null || RetrySchedule.exhausted(last.getAttempt()));
        }
        return observes ? Step.of(StepName.IMPORT, State.WAITING)
                : Step.of(StepName.IMPORT, State.ATTENTION, FollowUpCode.IMPORT_NEEDED, Action.IMPORT_AGAIN);
    }

    private Step adrIndex(UUID projectId, UUID sourceId, String observed, String ingested, boolean upToDate) {
        if (!indexes) return Step.of(StepName.ADR_INDEX, State.DISABLED);
        if (ingested == null) return Step.of(StepName.ADR_INDEX, State.WAITING);
        if (vectorSpace.expectedKey().isEmpty()) return notConfigured();
        RetrievalCorpusGeneration candidate = generations
                .findCandidate(projectId, sourceId, DocumentCorpus.ADR)
                .filter(generation -> generation.builtFor(DocumentCorpus.ADR, documentRoots.rootsFor(sourceId))).orElse(null);
        if (candidate == null) {
            if (upToDate) return Step.of(StepName.ADR_INDEX, State.OK);
            // An existing index follows the import, so it is the import that must catch up first.
            return !ingested.equalsIgnoreCase(observed)
                    && generations.findActive(projectId, sourceId, DocumentCorpus.ADR)
                            .filter(generation -> generation.builtFor(DocumentCorpus.ADR, documentRoots.rootsFor(sourceId))).isPresent()
                    ? Step.of(StepName.ADR_INDEX, State.WAITING)
                    : Step.of(StepName.ADR_INDEX, State.ATTENTION, FollowUpCode.INDEX_NOT_STARTED, Action.START_INDEX);
        }
        if ("INCOMPLETE".equals(candidate.getStatus())) {
            Instant next = safeMode ? null : candidate.getNextAttemptAt();
            return failed(StepName.ADR_INDEX, known(candidate.getFailureCode()), candidate.getFailingSince(),
                    candidate.getAttempt(), next, next == null);
        }
        String waiting = queue.findWaitingReason(candidate.getGenerationId()).orElse("");
        return switch (waiting) {
            case "EMBEDDING_PROVIDER_NOT_CONFIGURED" -> notConfigured();
            case "EMBEDDING_QUOTA_SUSPENDED" -> quota.manualResumeRequired()
                    ? Step.of(StepName.ADR_INDEX, State.ATTENTION, FollowUpCode.EMBEDDING_QUOTA_SUSPENDED,
                            Action.CHECK_CONFIGURATION)
                    : Step.of(StepName.ADR_INDEX, State.WAITING, FollowUpCode.EMBEDDING_QUOTA_SUSPENDED, Action.NONE);
            default -> Step.of(StepName.ADR_INDEX, State.RUNNING);
        };
    }

    private static Step notConfigured() {
        return Step.of(StepName.ADR_INDEX, State.WAITING, FollowUpCode.EMBEDDING_NOT_CONFIGURED,
                Action.CHECK_CONFIGURATION);
    }

    private static Step failed(StepName step, FollowUpCode code, Instant since, Integer attempts, Instant next,
            boolean attention) {
        return new Step(step, attention ? State.ATTENTION : State.RETRYING, code, since, attempts, next,
                attention ? action(step, code) : Action.NONE);
    }

    /** Failures recorded before Story 0319 have no code. */
    private static FollowUpCode known(FollowUpCode code) {
        return code == null ? FollowUpCode.INTERNAL : code;
    }

    private static Action action(StepName step, FollowUpCode code) {
        return switch (code) {
            case SOURCE_UNREACHABLE, WORKSPACE_PERMISSION, GIT_TIMEOUT -> Action.CHECK_ACCESS;
            case HISTORY_DIVERGED -> Action.REVIEW_HISTORY;
            case CONTENT_BLOCKED -> Action.REVIEW_CONTENT;
            case EMBEDDING_FAILED, INDEX_BUDGET_EXCEEDED -> Action.CHECK_CONFIGURATION;
            // An import also rebuilds the local copy that lost the revision.
            case REVISION_MISSING -> step == StepName.OBSERVE ? Action.CHECK_ACCESS : Action.IMPORT_AGAIN;
            default -> switch (step) {
                case OBSERVE -> Action.CHECK_ACCESS;
                case IMPORT -> Action.IMPORT_AGAIN;
                case ADR_INDEX -> Action.START_INDEX;
            };
        };
    }
}
