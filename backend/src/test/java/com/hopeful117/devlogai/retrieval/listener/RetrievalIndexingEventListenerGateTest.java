package com.hopeful117.devlogai.retrieval.listener;

import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.event.DecisionChangedEvent;
import com.hopeful117.devlogai.retrieval.event.InsightAcceptedEvent;
import com.hopeful117.devlogai.retrieval.event.StoryStatusChangedEvent;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingService;
import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

/** Story 0270 A2 AC1: no project-wide content is queued while the channel is disabled. */
class RetrievalIndexingEventListenerGateTest {

    private static void fireAll(RetrievalIndexingEventListener listener) {
        UUID project = UUID.randomUUID();
        listener.onInsightAccepted(new InsightAcceptedEvent(project, UUID.randomUUID()));
        listener.onStoryStatusChanged(new StoryStatusChangedEvent(project, UUID.randomUUID()));
        listener.onDecisionChanged(new DecisionChangedEvent(project, UUID.randomUUID()));
    }

    @Test
    void disabledChannelQueuesNothing() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        fireAll(new RetrievalIndexingEventListener(queue, mock(RetrievalDocumentIndexingService.class),
                ProjectWideIndexingPolicy.of(false)));

        verifyNoInteractions(queue);
    }

    @Test
    void enabledChannelKeepsQueuing() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        fireAll(new RetrievalIndexingEventListener(queue, mock(RetrievalDocumentIndexingService.class),
                ProjectWideIndexingPolicy.of(true)));

        verify(queue, times(3)).save(any());
    }
}
