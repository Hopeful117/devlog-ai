package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import org.junit.jupiter.api.Test;

import org.mockito.ArgumentCaptor;

import java.time.Clock;
import java.util.List;
import java.util.UUID;
import java.util.stream.IntStream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** Story 0270 A2-D3: selection is ADR-only while the project-wide channel is disabled. */
class RetrievalIndexingQueueProcessorGateTest {

    private static final AdrIndexingTriggerProperties DISABLED = new AdrIndexingTriggerProperties(false, false);
    private final RetrievalCorpusGenerationRepository generations = mock(RetrievalCorpusGenerationRepository.class);
    private final CorpusIndexingRunService runs = mock(CorpusIndexingRunService.class);

    /** Story 0319: a retry that cannot start neither stops the others nor the queue. */
    @Test
    void dueRetriesStartOnlyWhileAdrIndexingIsEnabled() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        var due = new RetrievalCorpusGenerationRepository.DueRetry(
                UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID());
        when(generations.findDueRetries(any())).thenReturn(List.of(due, due));
        when(runs.retryDue(any(), any(), any())).thenThrow(new IllegalStateException("unavailable"));

        for (boolean enabled : new boolean[]{false, true}) {
            new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                    ProjectWideIndexingPolicy.of(false), new CorpusIndexingPolicy(false),
                    new AdrIndexingTriggerProperties(enabled, false), generations, runs, Clock.systemUTC()).process();
            verify(runs, times(enabled ? 2 : 0)).retryDue(due.projectId(), due.sourceId(), due.generationId());
        }
        verify(queue, times(2)).findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(anyString(), any());
    }

    @Test
    void disabledChannelSelectsOnlyAdrJobs() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        when(queue.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(anyString(), any())).thenReturn(List.of());

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(false), new CorpusIndexingPolicy(false), DISABLED, generations, runs, Clock.systemUTC()).process();

        verify(queue).findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                eq("PENDING"), eq(List.of("ADR_INVENTORY", "ADR_DOCUMENT")));
        verify(queue, never()).findTop10ByStatusAndSourceTypeNotInOrderByQueuedAtAsc(anyString(), any());
    }

    @Test
    void enabledChannelAlsoSelectsProjectWideJobsButNeverCorpusOnes() {
        var queue = mock(RetrievalIndexingQueueRepository.class);

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(true), new CorpusIndexingPolicy(false), DISABLED, generations, runs, Clock.systemUTC()).process();

        verify(queue).findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                eq("PENDING"), eq(List.of("ADR_INVENTORY", "ADR_DOCUMENT")));
        verify(queue).findTop10ByStatusAndSourceTypeNotInOrderByQueuedAtAsc(eq("PENDING"),
                eq(List.of("ADR_INVENTORY", "ADR_DOCUMENT", "STORY_INVENTORY", "STORY_DOCUMENT")));
    }

    /** Story 0312: a large corpus cannot delay a small one, and an idle channel wastes no slot. */
    @Test
    void eachRunSharesItsSlotsBetweenCorpora() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        var delegate = mock(RetrievalIndexingQueueProcessorDelegate.class);
        var policy = mock(CorpusIndexingPolicy.class);
        when(policy.indexable()).thenReturn(List.of(DocumentCorpus.ADR, DocumentCorpus.ENGINEERING_STORY));
        when(queue.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                "PENDING", DocumentCorpus.ADR.jobTypes())).thenReturn(jobs("ADR_DOCUMENT", 2));
        when(queue.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                "PENDING", DocumentCorpus.ENGINEERING_STORY.jobTypes())).thenReturn(jobs("STORY_DOCUMENT", 10));

        new RetrievalIndexingQueueProcessor(queue, delegate, ProjectWideIndexingPolicy.of(false), policy,
                DISABLED, generations, runs, Clock.systemUTC()).process();

        var processed = ArgumentCaptor.forClass(RetrievalIndexingQueueEntry.class);
        verify(delegate, times(10)).processEntry(processed.capture());
        assertThat(processed.getAllValues()).extracting(RetrievalIndexingQueueEntry::getSourceType)
                .startsWith("ADR_DOCUMENT", "STORY_DOCUMENT", "ADR_DOCUMENT", "STORY_DOCUMENT")
                .filteredOn("STORY_DOCUMENT"::equals).hasSize(8);
    }

    private static List<RetrievalIndexingQueueEntry> jobs(String type, int count) {
        return IntStream.range(0, count)
                .mapToObj(index -> RetrievalIndexingQueueEntry.builder().sourceType(type).build()).toList();
    }
}
