package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.history.repository.ProjectCommitRepository;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.UUID;

/**
 * The single guarded way to advance the ingested revision after a committed import (Story 0318).
 *
 * <p>It takes the lock that serializes the imports of a source, then compares the two revisions
 * through the stored commit graph. An older import that finishes late can therefore never move the
 * checkpoint backwards.</p>
 */
@Service
@RequiredArgsConstructor
public class RepositoryCheckpointService {

    private final ProjectCommitRepository commits;
    private final ProjectFreshnessService freshness;

    /** For a target that change detection already observed. */
    @Transactional
    public CheckpointOutcome advance(UUID projectId, UUID sourceId, String importedRevision) {
        return advance(projectId, sourceId, importedRevision, false);
    }

    /** For an import that itself resolved the current head of the default branch. */
    @Transactional
    public CheckpointOutcome observeAndAdvance(UUID projectId, UUID sourceId, String importedRevision) {
        return advance(projectId, sourceId, importedRevision, true);
    }

    private CheckpointOutcome advance(UUID projectId, UUID sourceId, String imported, boolean observe) {
        commits.lockImport(sourceId);
        String ingested = freshness.latest(projectId, sourceId)
                .map(value -> value.source().ingestedRevision())
                .orElse(null);
        CheckpointOutcome outcome;
        if (ingested == null) {
            outcome = CheckpointOutcome.ADVANCED;
        } else if (ingested.equalsIgnoreCase(imported)) {
            outcome = CheckpointOutcome.UNCHANGED;
        } else if (commits.isStoredAncestor(sourceId, ingested, imported)) {
            outcome = CheckpointOutcome.ADVANCED;
        } else if (commits.isStoredAncestor(sourceId, imported, ingested)) {
            // A newer import already recorded its revision; this one observed nothing newer.
            return CheckpointOutcome.UNCHANGED;
        } else {
            outcome = CheckpointOutcome.DIVERGED;
        }
        if (observe) {
            freshness.recordObservedRevision(projectId, sourceId, imported);
        }
        if (outcome == CheckpointOutcome.ADVANCED) {
            freshness.recordIngestedRevision(projectId, sourceId, imported);
        }
        return outcome;
    }
}
