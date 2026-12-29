package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.projectfreshness.FollowedRepositoryState;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.util.Optional;
import java.util.UUID;

/** Reads the observation failures and the active ADR index for the freshness state (Story 0320). */
@Component
class FollowedRepositoryStateReader implements FollowedRepositoryState {

    private final RepositoryObservationFailures observationFailures;
    private final CorpusIndexingRunService indexes;
    private final Clock clock;
    private final boolean adrIndexEnabled;
    private final boolean observes;

    FollowedRepositoryStateReader(RepositoryObservationFailures observationFailures, CorpusIndexingRunService indexes,
            Clock clock, AdrIndexingTriggerProperties adrIndexing,
            @Value("${devlog.repository-observation.enabled:false}") boolean observationEnabled,
            @Value("${devlog.recovery.safe-mode:false}") boolean safeMode) {
        this.observationFailures = observationFailures;
        this.indexes = indexes;
        this.clock = clock;
        this.adrIndexEnabled = adrIndexing.enabled();
        this.observes = observationEnabled && !safeMode;
    }

    @Override
    public boolean observationNeedsAttention(UUID sourceId) {
        return observes && observationFailures.find(sourceId)
                .filter(failure -> failure.needsAttention(clock.instant())).isPresent();
    }

    @Override
    public boolean adrIndexEnabled() {
        return adrIndexEnabled;
    }

    @Override
    public Optional<String> adrIndexedRevision(UUID projectId, UUID sourceId, String importedRevision) {
        return indexes.coveredRevision(DocumentCorpus.ADR, projectId, sourceId, importedRevision);
    }
}
