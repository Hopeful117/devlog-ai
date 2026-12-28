package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.history.dto.HistoryImportResult;
import com.hopeful117.devlogai.history.service.ProjectHistoryService;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.util.UUID;

/**
 * An import requested by a user or an agent (Story 0318). Only an import of the default branch counts
 * as catching up. Not transactional on purpose: the import commits first, so a checkpoint failure
 * never loses stored commits.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ExplicitHistoryImportService {

    private final ProjectHistoryService history;
    private final RepositoryCheckpointService checkpoints;
    private final SourceRepository sources;

    public ExplicitHistoryImportResponse importHistory(UUID sourceId, String revision) {
        HistoryImportResult result = history.importHistory(sourceId, revision);
        boolean defaultBranch = revision == null || revision.isBlank();
        return ExplicitHistoryImportResponse.of(result,
                defaultBranch ? catchUp(sourceId, result.resolvedRevision()) : CheckpointOutcome.NOT_APPLICABLE);
    }

    private CheckpointOutcome catchUp(UUID sourceId, String revision) {
        try {
            Source source = sources.findWithProjectById(sourceId)
                    .orElseThrow(() -> new EntityNotFoundException("Source", sourceId));
            return checkpoints.observeAndAdvance(source.getProject().getId(), sourceId, revision);
        } catch (RuntimeException failure) {
            log.warn("History of source {} was imported but its checkpoint was not updated: {}",
                    sourceId, failure.getClass().getSimpleName());
            return CheckpointOutcome.FAILED;
        }
    }
}
