package com.hopeful117.devlogai.retrieval.listener;

import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.event.DecisionChangedEvent;
import com.hopeful117.devlogai.retrieval.event.InsightAcceptedEvent;
import com.hopeful117.devlogai.retrieval.event.StoryStatusChangedEvent;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@Component
@RequiredArgsConstructor
@Slf4j
public class RetrievalIndexingEventListener {

    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalDocumentIndexingService indexingService;
    private final ProjectWideIndexingPolicy projectWidePolicy;

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void onInsightAccepted(InsightAcceptedEvent event) {
        enqueue(event.projectId(), "INSIGHT", event.insightId());
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void onStoryStatusChanged(StoryStatusChangedEvent event) {
        enqueue(event.projectId(), "STORY", event.storyId());
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void onDecisionChanged(DecisionChangedEvent event) {
        enqueue(event.projectId(), "DECISION", event.decisionId());
    }

    private void enqueue(UUID projectId, String sourceType, UUID sourceId) {
        // Story 0270 A2-D3: no backlog of project-wide content while the channel is disabled.
        if (!projectWidePolicy.enabled()) {
            return;
        }
        queueRepository.save(RetrievalIndexingQueueEntry.builder()
                .projectId(projectId)
                .sourceType(sourceType)
                .sourceId(sourceId)
                .queuedAt(Instant.now())
                .status("PENDING")
                .attempts(0)
                .build());
    }

}
