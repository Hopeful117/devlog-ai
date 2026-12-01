package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** Story 0270 A2-D3: selection is ADR-only while the project-wide channel is disabled. */
class RetrievalIndexingQueueProcessorGateTest {

    @Test
    void disabledChannelSelectsOnlyAdrJobs() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        when(queue.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(anyString(), any())).thenReturn(List.of());

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(false)).process();

        verify(queue).findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                eq("PENDING"), eq(List.of("ADR_INVENTORY", "ADR_DOCUMENT")));
        verify(queue, never()).findTop10ByStatusOrderByQueuedAtAsc(anyString());
    }

    @Test
    void enabledChannelKeepsFullSelection() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        when(queue.findTop10ByStatusOrderByQueuedAtAsc(anyString())).thenReturn(List.of());

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(true)).process();

        verify(queue).findTop10ByStatusOrderByQueuedAtAsc("PENDING");
    }
}
