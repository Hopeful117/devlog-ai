package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.retrieval.entity.RetrievalAdrIndexCoverage;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalAdrIndexCoverageRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AdrIndexingRunService {

    private final JdbcTemplate jdbc;
    private final RetrievalAdrIndexCoverageRepository coverageRepository;
    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalDocumentRepository documentRepository;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;

    @Value("${devlog.retrieval.embedding.default-model:text-embedding-3-small}")
    private String configuredModel;

    /**
     * Creates/reuses the latest single-revision ADR inventory generation.
     * The checkpoint row is locked before the coverage row so that sync,
     * indexing and finalization use the same serialization order.
     */
    @Transactional
    public UUID schedule(UUID projectId, UUID sourceId, String targetRevision, boolean retryFailed) {
        // Story 0268 D1: without a Core-configured vector space no generation may exist.
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (vectorSpaceId == null) {
            return null;
        }
        String ingested = jdbc.query("""
                        SELECT ingested_revision
                        FROM project_source_freshness
                        WHERE project_id = ? AND source_id = ?
                        FOR UPDATE
                        """,
                result -> result.next() ? result.getString(1) : null,
                projectId, sourceId);
        if (ingested == null || !ingested.equalsIgnoreCase(targetRevision)) {
            return null;
        }

        var existing = coverageRepository.lockByScope(projectId, sourceId);
        if (existing.isPresent()) {
            RetrievalAdrIndexCoverage current = existing.get();
            // D3: an incompatible vector-space change requires a new generation.
            boolean sameRun = current.getTargetRevision().equalsIgnoreCase(targetRevision)
                    && current.getEmbeddingModel().equals(configuredModel)
                    && vectorSpaceId.equals(current.getVectorSpaceId());
            if (sameRun && (!retryFailed || !"INCOMPLETE".equals(current.getStatus()))) {
                return current.getGenerationId();
            }
        }

        UUID generation = UUID.randomUUID();
        RetrievalAdrIndexCoverage coverage = RetrievalAdrIndexCoverage.builder()
                .projectId(projectId)
                .sourceRepositoryId(sourceId)
                .generationId(generation)
                .targetRevision(targetRevision)
                .embeddingModel(configuredModel)
                .vectorSpaceId(vectorSpaceId)
                .status("PENDING")
                .expectedDocuments(0)
                .indexedDocuments(0)
                .failedDocuments(0)
                .startedAt(Instant.now())
                .build();
        coverageRepository.save(coverage);

        queueRepository.save(RetrievalIndexingQueueEntry.builder()
                .projectId(projectId)
                .sourceRepositoryId(sourceId)
                .sourceType("ADR_INVENTORY")
                .sourceId(sourceId)
                .targetRevision(targetRevision)
                .generationId(generation)
                .queuedAt(Instant.now())
                .status("PENDING")
                .attempts(0)
                .build());
        return generation;
    }

    @Transactional
    public boolean acceptInventory(UUID projectId, UUID sourceId, String revision,
            UUID generation, AdrRepositoryDocumentInventory.Inventory inventory,
            RetrievalIndexingQueueEntry inventoryJob) {
        String ingested = lockIngestedRevision(projectId, sourceId);
        var coverage = coverageRepository.lockByScope(projectId, sourceId).orElse(null);
        if (coverage == null || !generation.equals(coverage.getGenerationId())
                || !revision.equalsIgnoreCase(coverage.getTargetRevision())
                || !revision.equalsIgnoreCase(ingested)
                || !configuredModel.equals(coverage.getEmbeddingModel())
                || !currentVectorSpace(coverage)
                || !sourceId.equals(inventory.commit().sourceId())
                || !revision.equalsIgnoreCase(inventory.commit().objectId())) {
            inventoryJob.setStatus("STALE");
            inventoryJob.setLastError("Inventory generation or revision is no longer authoritative");
            inventoryJob.setClaimedAt(null);
            queueRepository.save(inventoryJob);
            return false;
        }

        coverage.setStatus("IN_PROGRESS");
        coverage.setInventoryDigest(inventory.digest());
        coverage.setExpectedDocuments(inventory.documents().size());
        coverage.setIndexedDocuments(0);
        coverage.setFailedDocuments(0);
        coverage.setLastError(null);
        coverageRepository.save(coverage);

        for (AdrRepositoryDocumentInventory.AdrFile file : inventory.documents()) {
            queueRepository.save(RetrievalIndexingQueueEntry.builder()
                    .projectId(projectId)
                    .sourceRepositoryId(sourceId)
                    .sourceType("ADR_DOCUMENT")
                    .sourceId(file.sourceId())
                    .sourcePath(file.path())
                    .contentHash(file.contentHash())
                    .targetRevision(revision)
                    .generationId(generation)
                    .queuedAt(Instant.now())
                    .status("PENDING")
                    .attempts(0)
                    .lastError(null)
                    .build());
        }
        inventoryJob.setStatus("DONE");
        inventoryJob.setClaimedAt(null);
        queueRepository.save(inventoryJob);
        return true;
    }

    @Transactional
    public void finalizeCoverage(UUID projectId, UUID sourceId, UUID generation) {
        String ingested = lockIngestedRevision(projectId, sourceId);
        var coverage = coverageRepository.lockByScope(projectId, sourceId).orElse(null);
        if (coverage == null || !generation.equals(coverage.getGenerationId())
                || !coverage.getTargetRevision().equalsIgnoreCase(ingested)
                || !coverage.getEmbeddingModel().equals(configuredModel)
                || !currentVectorSpace(coverage)
                || !"IN_PROGRESS".equals(coverage.getStatus())) {
            return;
        }

        var jobs = queueRepository.findByGenerationIdAndSourceType(generation, "ADR_DOCUMENT");
        long failed = jobs.stream().filter(job -> "FAILED".equals(job.getStatus())).count();
        long stale = jobs.stream().filter(job -> "STALE".equals(job.getStatus())).count();
        long done = jobs.stream().filter(job -> "DONE".equals(job.getStatus())).count();
        if (failed > 0 || stale > 0) {
            coverage.setFailedDocuments((int) (failed + stale));
            coverage.setIndexedDocuments((int) done);
            coverage.setStatus("INCOMPLETE");
            coverage.setLastError("One or more ADR document indexing jobs failed or became stale");
            coverageRepository.save(coverage);
            return;
        }
        if (done != coverage.getExpectedDocuments() || jobs.size() != coverage.getExpectedDocuments()) {
            return;
        }

        for (RetrievalIndexingQueueEntry job : jobs) {
            if (job.getSourcePath() == null
                    || !documentRepository
                    .existsByProjectIdAndSourceRepositoryIdAndSourceTypeAndSourceIdAndSourceRevisionAndIndexGenerationIdAndEmbeddingModelAndContentHash(
                            projectId, sourceId, "ADR_DOCUMENT", job.getSourceId(),
                            coverage.getTargetRevision(), generation, coverage.getEmbeddingModel(),
                            job.getContentHash())) {
                coverage.setStatus("INCOMPLETE");
                coverage.setFailedDocuments(1);
                coverage.setLastError("Indexed ADR rows do not match the complete inventory");
                coverageRepository.save(coverage);
                return;
            }
        }

        var retainedIds = jobs.stream().map(RetrievalIndexingQueueEntry::getSourceId).distinct().toList();
        if (retainedIds.isEmpty()) {
            documentRepository.deleteAllAdrDocumentsForSource(projectId, sourceId);
        } else {
            documentRepository.deleteAdrDocumentsNotIn(projectId, sourceId, retainedIds);
        }
        coverage.setIndexedDocuments((int) done);
        coverage.setFailedDocuments(0);
        coverage.setStatus("COMPLETE");
        coverage.setCompletedAt(Instant.now());
        coverage.setLastError(null);
        coverageRepository.save(coverage);
    }

    @Transactional
    public void markInventoryFailure(RetrievalIndexingQueueEntry entry, String message) {
        if (entry.getGenerationId() == null || entry.getSourceRepositoryId() == null) return;
        var coverage = coverageRepository.lockByScope(entry.getProjectId(), entry.getSourceRepositoryId())
                .orElse(null);
        if (coverage == null || !entry.getGenerationId().equals(coverage.getGenerationId())) return;
        coverage.setStatus("INCOMPLETE");
        coverage.setFailedDocuments(Math.max(1, coverage.getFailedDocuments()));
        coverage.setLastError(message);
        coverageRepository.save(coverage);
    }

    private String lockIngestedRevision(UUID projectId, UUID sourceId) {
        return jdbc.query("""
                        SELECT ingested_revision
                        FROM project_source_freshness
                        WHERE project_id = ? AND source_id = ?
                        FOR UPDATE
                        """,
                result -> result.next() ? result.getString(1) : null,
                projectId, sourceId);
    }

    public String configuredModel() {
        return configuredModel;
    }

    public boolean vectorSpaceConfigured() {
        return vectorSpaceResolver.expectedKey().isPresent();
    }

    private boolean currentVectorSpace(RetrievalAdrIndexCoverage coverage) {
        return vectorSpaceResolver.expectedKey()
                .map(expected -> expected.equals(coverage.getVectorSpaceId()))
                .orElse(false);
    }
}
