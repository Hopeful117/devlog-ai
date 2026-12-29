package com.hopeful117.devlogai.repositoryobservation;

import com.hopeful117.devlogai.followup.FailureClassifier;
import com.hopeful117.devlogai.followup.RepositoryObservationFailures;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJob;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobRepository;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.OptionalInt;
import java.util.UUID;

/**
 * Outer detection adapter (ADR-062): a thin scheduled probe producing
 * observations only. For every eligible active Git source it observes the
 * current immutable HEAD revision and records it through the freshness
 * boundary. It never imports, synchronizes, analyzes or mutates anything —
 * STALE is an observation, not a command.
 *
 * <p>Concurrency: fixedDelay guarantees non-overlapping cycles; the default
 * single-thread task scheduler serializes all scheduled work. Single-instance
 * deployment assumed.
 *
 * <p>After recording an observed revision, if the revision is newer than the
 * current ingestedRevision, a RepositorySyncJob is created to synchronize
 * deterministic repository state from the previous ingested revision to the
 * newly observed revision. The job is persisted; execution is handled by the
 * sync pipeline outside this observer.</p>
 *
 * <p>The switch applies to this component, not only to scheduling: Core enables
 * scheduling for other work as well.</p>
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "devlog.repository-observation", name = "enabled", havingValue = "true")
@RequiredArgsConstructor
public class ScheduledRepositoryChangeDetector {

    private final SourceRepository sources;
    private final ProjectFreshnessService freshnessService;
    private final RepositoryRevisionProbe revisionProbe;
    private final RepositorySyncJobRepository syncJobRepository;
    private final RepositoryObservationFailures observationFailures;
    private final Clock clock;

    @Scheduled(
            fixedDelayString = "${devlog.repository-observation.interval:300s}",
            initialDelayString = "${devlog.repository-observation.initial-delay:30s}"
    )
    public void detectRepositoryChanges() {
        List<Source> eligible = sources.findByTypeAndActiveTrueOrderByProjectIdAscCreatedAtAscIdAsc(
                SourceType.GIT_REPOSITORY);
        for (Source source : eligible) {
            observeQuietly(source);
        }
    }

    private void observeQuietly(Source source) {
        String previous = null;
        try {
            UUID projectId = source.getProject().getId();
            previous = previousObservedRevision(projectId, source);
            String observed = probe(source);
            ProjectFreshnessResponse recorded = freshnessService.recordObservedRevision(
                    projectId, source.getId(), observed);
            boolean changed = previous == null || !previous.equalsIgnoreCase(observed);
            if (changed) {
                log.info("Repository revision observed for source {} (project {}): "
                                + "{} -> {} ({}, baseline {}, guidance {})",
                        source.getId(), projectId,
                        previous == null ? "unknown" : previous.substring(0, Math.min(12, previous.length())),
                        observed.substring(0, Math.min(12, observed.length())),
                        recorded.status(),
                        recorded.baseline() == null || recorded.baseline().analyzedRevision() == null
                                ? "none" : recorded.baseline().analyzedRevision()
                                                .substring(0, Math.min(12, recorded.baseline().analyzedRevision().length())),
                        recorded.guidance());
            } else {
                log.debug("Repository revision unchanged for source {}: {} ({})",
                        source.getId(), observed.substring(0, 12), recorded.status());
            }
            // Scheduling depends on deterministic state being behind — NOT on the
            // observation having just changed: an unchanged HEAD can still require
            // synchronization when ingestion never ran or previously failed.
            scheduleSyncIfBehind(source, projectId, observed);
        } catch (RuntimeException failure) {
            log.warn("Repository HEAD observation failed for source {}; previous "
                            + "checkpoint preserved ({}): {}",
                    source.getId(),
                    previous == null ? "none" : previous.substring(0, Math.min(12, previous.length())),
                    failure.getMessage());
        }
    }

    private String probe(Source source) {
        String observed;
        try {
            observed = revisionProbe.probeHead(source);
        } catch (RuntimeException failure) {
            observationFailures.record(source.getId(), FailureClassifier.classify(failure), clock.instant());
            throw failure;
        }
        observationFailures.clear(source.getId());
        return observed;
    }

    /**
     * Story 0319: position of the next job in its series, or empty while no attempt is due. A series
     * holds the failed jobs that started from the current ingested revision, so any success ends it.
     */
    private OptionalInt dueAttempt(UUID projectId, Source source, String ingested, String observed) {
        RepositorySyncJob last = syncJobRepository
                .findTopByProjectIdAndSourceIdOrderByCreatedAtDesc(projectId, source.getId()).orElse(null);
        if (last == null || !last.failedFrom(ingested)) return OptionalInt.of(1);
        if (last.getFailureCode() != null && last.getFailureCode().lasting()
                && observed.equalsIgnoreCase(last.getToRevision())) {
            return OptionalInt.empty();
        }
        Instant next = last.getNextAttemptAt();
        return next != null && clock.instant().isBefore(next)
                ? OptionalInt.empty() : OptionalInt.of(last.getAttempt() + 1);
    }

    private void scheduleSyncIfBehind(Source source, UUID projectId, String observed) {
        String ingested = ingestedRevision(projectId, source);
        boolean behind = observed != null
                && (ingested == null || !observed.equalsIgnoreCase(ingested));
        if (!behind || syncJobRepository.existsBySourceIdAndStatusIn(
                source.getId(), List.of(RepositorySyncJob.SyncStatus.PENDING,
                        RepositorySyncJob.SyncStatus.RUNNING))) {
            return;
        }
        OptionalInt attempt = dueAttempt(projectId, source, ingested, observed);
        if (attempt.isEmpty()) return;
        boolean initialImport = ingested == null;
        RepositorySyncJob job = RepositorySyncJob.builder()
                .project(source.getProject())
                .source(source)
                .fromRevision(initialImport ? null : ingested)
                .toRevision(observed)
                .reason(initialImport
                        ? RepositorySyncJob.SyncReason.INITIAL_IMPORT
                        : RepositorySyncJob.SyncReason.REPOSITORY_CHANGE_DETECTED)
                .status(RepositorySyncJob.SyncStatus.PENDING)
                .attempt(attempt.getAsInt())
                .build();
        syncJobRepository.save(job);
        log.info("Repository sync job scheduled for source {}: {} -> {}",
                source.getId(),
                initialImport ? "initial" : ingested.substring(0, Math.min(12, ingested.length())),
                observed.substring(0, Math.min(12, observed.length())));
    }

    private String previousObservedRevision(UUID projectId, Source source) {
        Optional<ProjectFreshnessResponse> latest = freshnessService.latest(
                projectId, source.getId());
        return latest.map(response -> response.source().currentRevision()).orElse(null);
    }

    private String ingestedRevision(UUID projectId, Source source) {
        Optional<ProjectFreshnessResponse> latest = freshnessService.latest(projectId, source.getId());
        return latest.map(response -> response.source().ingestedRevision()).orElse(null);
    }
}
