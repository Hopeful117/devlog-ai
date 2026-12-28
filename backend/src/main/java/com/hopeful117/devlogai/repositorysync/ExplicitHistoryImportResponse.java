package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.history.dto.HistoryImportResult;

import java.util.UUID;

/** The import result, plus what it did to the ingested revision (Story 0318). */
public record ExplicitHistoryImportResponse(
        UUID repositoryId,
        String resolvedRevision,
        int discoveredCommits,
        int importedCommits,
        int existingCommits,
        CheckpointOutcome checkpoint
) {
    static ExplicitHistoryImportResponse of(HistoryImportResult result, CheckpointOutcome checkpoint) {
        return new ExplicitHistoryImportResponse(result.repositoryId(), result.resolvedRevision(),
                result.discoveredCommits(), result.importedCommits(), result.existingCommits(), checkpoint);
    }
}
