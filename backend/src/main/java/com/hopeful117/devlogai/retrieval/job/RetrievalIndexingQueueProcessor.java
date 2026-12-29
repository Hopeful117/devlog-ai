package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.List;
import java.time.Clock;
import java.time.Instant;
import java.time.Duration;

@Component
@RequiredArgsConstructor
@Slf4j
public class RetrievalIndexingQueueProcessor {

    private static final int MAX_JOBS_PER_RUN = 10;

    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalIndexingQueueProcessorDelegate delegate;
    private final ProjectWideIndexingPolicy projectWidePolicy;
    private final CorpusIndexingPolicy corpusPolicy;
    private final AdrIndexingTriggerProperties adrIndexing;
    private final RetrievalCorpusGenerationRepository generationRepository;
    private final CorpusIndexingRunService runService;
    private final Clock clock;

    @Scheduled(
            initialDelayString = "${devlog.retrieval.queue.initial-delay-ms:30000}",
            fixedDelayString = "${devlog.retrieval.queue.process-delay-ms:30000}")
    public void process() {
        retryDueIndexes();
        queueRepository.releaseExpiredClaims(Instant.now().minus(Duration.ofMinutes(5)));
        List<RetrievalIndexingQueueEntry> pending = selectPending();
        if (pending.isEmpty()) {
            return;
        }
        log.debug("Processing {} pending retrieval indexing queue entries", pending.size());
        for (RetrievalIndexingQueueEntry entry : pending) {
            delegate.processEntry(entry);
        }
    }

    private void retryDueIndexes() {
        if (!adrIndexing.enabled()) return;
        for (var due : generationRepository.findDueRetries(clock.instant())) {
            try {
                runService.retryDue(due.projectId(), due.sourceId(), due.generationId());
            } catch (RuntimeException failure) {
                log.warn("Automatic index retry could not start for source {}: {}",
                        due.sourceId(), failure.getClass().getSimpleName());
            }
        }
    }

    /**
     * Takes jobs in turn from each document corpus and, when enabled, from the project-wide
     * channel, so a large corpus cannot delay a small one (Story 0312). While the project-wide
     * channel is off, its stale entries can neither be sent nor starve corpus jobs (Story 0270 A2-D3).
     */
    private List<RetrievalIndexingQueueEntry> selectPending() {
        List<Iterator<RetrievalIndexingQueueEntry>> channels = new ArrayList<>();
        for (DocumentCorpus corpus : corpusPolicy.indexable()) {
            channels.add(queueRepository.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                    "PENDING", corpus.jobTypes()).iterator());
        }
        if (projectWidePolicy.enabled()) {
            List<String> corpusTypes = Arrays.stream(DocumentCorpus.values())
                    .flatMap(corpus -> corpus.jobTypes().stream()).toList();
            channels.add(queueRepository.findTop10ByStatusAndSourceTypeNotInOrderByQueuedAtAsc(
                    "PENDING", corpusTypes).iterator());
        }
        List<RetrievalIndexingQueueEntry> selected = new ArrayList<>(MAX_JOBS_PER_RUN);
        while (selected.size() < MAX_JOBS_PER_RUN && channels.stream().anyMatch(Iterator::hasNext)) {
            for (Iterator<RetrievalIndexingQueueEntry> channel : channels) {
                if (channel.hasNext() && selected.size() < MAX_JOBS_PER_RUN) selected.add(channel.next());
            }
        }
        return selected;
    }
}
