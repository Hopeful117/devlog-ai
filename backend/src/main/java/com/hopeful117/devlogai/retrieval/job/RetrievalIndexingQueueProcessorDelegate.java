package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.decision.repository.DecisionRepository;
import com.hopeful117.devlogai.followup.CodedFailureException;
import com.hopeful117.devlogai.followup.FailureClassifier;
import com.hopeful117.devlogai.followup.FollowUpCode;
import com.hopeful117.devlogai.insight.entity.InsightStatus;
import com.hopeful117.devlogai.insight.repository.InsightRepository;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.factory.IndexableDocumentFactory;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingService;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
import com.hopeful117.devlogai.retrieval.client.EmbeddingCapabilityUnavailableException;
import java.time.Instant;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.Optional;

/**
 * Claims one queue entry at a time. Database writes are delegated to small
 * transactional services; external embedding and repository reads stay
 * outside database locks and transactions.
 */
@Component
@RequiredArgsConstructor
@Slf4j
public class RetrievalIndexingQueueProcessorDelegate {

    private static final int MAX_ATTEMPTS = 3;

    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalDocumentIndexingService indexingService;
    private final InsightRepository insightRepository;
    private final EngineeringStoryRepository storyRepository;
    private final DecisionRepository decisionRepository;
    private final CorpusIndexingQueueWorker corpusWorker;
    private final CorpusIndexingRunService corpusRunService;

    public void processEntry(RetrievalIndexingQueueEntry entry) {
        if (queueRepository.claimPending(entry.getId(), Instant.now()) != 1) return;
        entry.setStatus("PROCESSING");
        entry.setClaimedAt(Instant.now());
        try {
            if (inventoryJob(entry)) {
                corpusWorker.processInventory(entry);
                return;
            }
            if (documentJob(entry)) {
                IndexingResult result = corpusWorker.processDocument(entry);
                if (result == IndexingResult.DISABLED) {
                    entry.setStatus("PENDING");
                    entry.setClaimedAt(null);
                    return;
                }
                if (result == IndexingResult.DEFERRED) {
                    entry.setStatus("PENDING");
                    entry.setLastError("EMBEDDING_PROVIDER_NOT_CONFIGURED");
                    entry.setClaimedAt(null);
                    return;
                }
                if (result == IndexingResult.EMBEDDING_FAILED) {
                    throw new CodedFailureException(FollowUpCode.EMBEDDING_FAILED,
                            "Document embedding failed or was incompatible");
                }
                entry.setStatus(result == IndexingResult.STALE ? "STALE" : "DONE");
                entry.setClaimedAt(null);
                queueRepository.save(entry);
                corpusRunService.finalizeCoverage(
                        entry.getProjectId(), entry.getSourceRepositoryId(), entry.getGenerationId());
                return;
            }
            Optional<IndexableDocument> doc = buildDocument(entry);
            if (doc.isEmpty()) {
                entry.setStatus("DONE");
            } else {
                IndexingResult result = indexingService.index(doc.get());
                if (result == IndexingResult.DISABLED) {
                    // Story 0270 A2-D3: flag changed mid-run; keep the entry untouched for later.
                    entry.setStatus("PENDING");
                    entry.setClaimedAt(null);
                    return;
                }
                if (result == IndexingResult.DEFERRED) {
                    entry.setStatus("PENDING");
                    entry.setLastError("EMBEDDING_PROVIDER_NOT_CONFIGURED");
                    entry.setClaimedAt(null);
                    return;
                }
                if (result == IndexingResult.EMBEDDING_FAILED || result == IndexingResult.STALE) {
                    throw new IllegalStateException("Retrieval indexing did not persist a current vector");
                }
                entry.setStatus("DONE");
            }
            queueRepository.save(entry);
        } catch (EmbeddingQuotaSuspendedException suspended) {
            entry.setStatus("PENDING");
            entry.setLastError("EMBEDDING_QUOTA_SUSPENDED");
            entry.setClaimedAt(null);
            log.info("Embedding queue entry retained while provider quota is suspended sourceType={} sourceId={}",
                    entry.getSourceType(), entry.getSourceId());
        } catch (EmbeddingCapabilityUnavailableException unavailable) {
            entry.setStatus("PENDING");
            entry.setLastError("EMBEDDING_PROVIDER_NOT_CONFIGURED");
            entry.setClaimedAt(null);
            log.info("Embedding queue entry retained while capability is unconfigured sourceType={} sourceId={}",
                    entry.getSourceType(), entry.getSourceId());
        } catch (Exception e) {
            int attempts = entry.getAttempts() + 1;
            entry.setAttempts(attempts);
            entry.setLastError(e.getClass().getSimpleName() + ": " + e.getMessage());
            entry.setClaimedAt(null);
            if (attempts >= MAX_ATTEMPTS) {
                entry.setStatus("FAILED");
                log.warn("Queue entry marked FAILED after {} attempts sourceType={} sourceId={}",
                        MAX_ATTEMPTS, entry.getSourceType(), entry.getSourceId());
                if (inventoryJob(entry)) {
                    corpusRunService.markInventoryFailure(entry, FailureClassifier.classify(e), entry.getLastError());
                } else if (documentJob(entry)) {
                    // Saved first: finalization reads the jobs, and would otherwise leave the
                    // generation IN_PROGRESS for ever when its last document fails.
                    queueRepository.save(entry);
                    corpusRunService.finalizeCoverage(entry.getProjectId(), entry.getSourceRepositoryId(),
                            entry.getGenerationId(), FailureClassifier.classify(e));
                }
            } else {
                entry.setStatus("PENDING");
            }
        } finally {
            if (!"DONE".equals(entry.getStatus()) && !"STALE".equals(entry.getStatus())) {
                entry.setClaimedAt(null);
                queueRepository.save(entry);
            }
        }
    }

    private static boolean inventoryJob(RetrievalIndexingQueueEntry entry) {
        return DocumentCorpus.ofJobType(entry.getSourceType())
                .filter(corpus -> corpus.inventoryJobType().equals(entry.getSourceType())).isPresent();
    }

    private static boolean documentJob(RetrievalIndexingQueueEntry entry) {
        return DocumentCorpus.ofJobType(entry.getSourceType())
                .filter(corpus -> corpus.documentJobType().equals(entry.getSourceType())).isPresent();
    }

    private Optional<IndexableDocument> buildDocument(RetrievalIndexingQueueEntry entry) {
        return switch (entry.getSourceType()) {
            case "INSIGHT" -> insightRepository.findById(entry.getSourceId())
                    .filter(i -> InsightStatus.ACTIVE == i.getStatus())
                    .map(IndexableDocumentFactory::fromInsight);
            case "STORY" -> storyRepository.findById(entry.getSourceId())
                    .map(IndexableDocumentFactory::fromStory);
            case "DECISION" -> decisionRepository.findById(entry.getSourceId())
                    .map(IndexableDocumentFactory::fromDecision);
            default -> {
                log.warn("Unknown source type in indexing queue: {}", entry.getSourceType());
                yield Optional.empty();
            }
        };
    }
}
