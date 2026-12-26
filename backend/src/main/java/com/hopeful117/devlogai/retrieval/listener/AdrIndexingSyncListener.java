package com.hopeful117.devlogai.retrieval.listener;

import com.hopeful117.devlogai.projectfreshness.RepositoryRevisionIngestedEvent;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

@Component
@RequiredArgsConstructor
public class AdrIndexingSyncListener {

    private final CorpusIndexingRunService runService;

    @Value("${devlog.retrieval.adr-indexing.enabled:false}")
    private boolean enabled;

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onRepositoryRevisionIngested(RepositoryRevisionIngestedEvent event) {
        if (!enabled) return;
        runService.schedule(event.projectId(), event.sourceId(), event.ingestedRevision(), false);
    }
}
