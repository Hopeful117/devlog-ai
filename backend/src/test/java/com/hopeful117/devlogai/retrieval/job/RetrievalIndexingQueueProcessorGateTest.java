package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import org.junit.jupiter.api.Test;

import org.mockito.ArgumentCaptor;

import java.util.List;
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

    @Test
    void disabledChannelSelectsOnlyAdrJobs() {
        var queue = mock(RetrievalIndexingQueueRepository.class);
        when(queue.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(anyString(), any())).thenReturn(List.of());

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(false), new CorpusIndexingPolicy(false)).process();

        verify(queue).findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                eq("PENDING"), eq(List.of("ADR_INVENTORY", "ADR_DOCUMENT")));
        verify(queue, never()).findTop10ByStatusAndSourceTypeNotInOrderByQueuedAtAsc(anyString(), any());
    }

    @Test
    void enabledChannelAlsoSelectsProjectWideJobsButNeverCorpusOnes() {
        var queue = mock(RetrievalIndexingQueueRepository.class);

        new RetrievalIndexingQueueProcessor(queue, mock(RetrievalIndexingQueueProcessorDelegate.class),
                ProjectWideIndexingPolicy.of(true), new CorpusIndexingPolicy(false)).process();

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

        new RetrievalIndexingQueueProcessor(queue, delegate, ProjectWideIndexingPolicy.of(false), policy).process();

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
