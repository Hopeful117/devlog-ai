package com.hopeful117.devlogai.retrieval.listener;

import com.hopeful117.devlogai.projectfreshness.RepositoryRevisionIngestedEvent;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

/**
 * Story 0313: an import updates an existing Story index and never creates the first one. Nothing
 * happens while {@code devlog.retrieval.story-indexing.enabled} is off.
 */
@Component
@RequiredArgsConstructor
public class StoryIndexingSyncListener {

    private final CorpusIndexingRunService runService;

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onRepositoryRevisionIngested(RepositoryRevisionIngestedEvent event) {
        runService.update(DocumentCorpus.ENGINEERING_STORY,
                event.projectId(), event.sourceId(), event.ingestedRevision());
    }
}
