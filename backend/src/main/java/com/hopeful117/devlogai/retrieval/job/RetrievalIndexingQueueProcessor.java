package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.List;
import java.time.Instant;
import java.time.Duration;

@Component
@RequiredArgsConstructor
@Slf4j
public class RetrievalIndexingQueueProcessor {

    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalIndexingQueueProcessorDelegate delegate;
    private final com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy projectWidePolicy;

    @Scheduled(
            initialDelayString = "${devlog.retrieval.queue.initial-delay-ms:30000}",
            fixedDelayString = "${devlog.retrieval.queue.process-delay-ms:30000}")
    public void process() {
        queueRepository.releaseExpiredClaims(Instant.now().minus(Duration.ofMinutes(5)));
        // Story 0270 A2-D3: while the project-wide channel is off, only ADR jobs are selected, so
        // stale non-ADR entries can neither be sent nor starve ADR jobs at the head of the queue.
        List<RetrievalIndexingQueueEntry> pending = projectWidePolicy.enabled()
                ? queueRepository.findTop10ByStatusOrderByQueuedAtAsc("PENDING")
                : queueRepository.findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
                        "PENDING", com.hopeful117.devlogai.retrieval.config.ProjectWideIndexingPolicy.ADR_SOURCE_TYPES);
        if (pending.isEmpty()) {
            return;
        }
        log.debug("Processing {} pending retrieval indexing queue entries", pending.size());
        for (RetrievalIndexingQueueEntry entry : pending) {
            delegate.processEntry(entry);
        }
    }
}
