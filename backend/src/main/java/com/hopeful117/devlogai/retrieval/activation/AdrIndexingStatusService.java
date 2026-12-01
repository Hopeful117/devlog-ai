package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.repository.RetrievalAdrIndexCoverageRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Story 0270 A3-D3: owner-only, read-only status of ADR indexing for one source.
 * Replaces direct SQL monitoring; never calls an embedding provider.
 */
@Service
public class AdrIndexingStatusService {

    private final AdrIndexingAdminService adminService;
    private final RetrievalAdrIndexCoverageRepository coverageRepository;
    private final RetrievalIndexingQueueRepository queueRepository;
    private final EmbeddingQuotaScopeService quotaService;

    public AdrIndexingStatusService(AdrIndexingAdminService adminService,
            RetrievalAdrIndexCoverageRepository coverageRepository,
            RetrievalIndexingQueueRepository queueRepository,
            EmbeddingQuotaScopeService quotaService) {
        this.adminService = adminService;
        this.coverageRepository = coverageRepository;
        this.queueRepository = queueRepository;
        this.quotaService = quotaService;
    }

    public AdrIndexingStatusResponse status(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        UUID repositoryId = adminService.requireOwnedSource(principal, projectId, sourceId).getId();

        AdrIndexingStatusResponse.Coverage coverage = coverageRepository
                .findByProjectIdAndSourceRepositoryId(projectId, repositoryId)
                .map(row -> new AdrIndexingStatusResponse.Coverage(
                        row.getGenerationId(), row.getStatus(), row.getTargetRevision(), row.getChunkerVersion(),
                        row.getVectorSpaceId(), row.getExpectedDocuments(), row.getIndexedDocuments(),
                        row.getFailedDocuments(), row.getExpectedChunks(), row.getIndexedChunks(),
                        row.getPlannedProviderCalls(), row.getStartedAt(), row.getCompletedAt(),
                        row.getLastError()))
                .orElse(null);

        Map<String, Long> queue = new LinkedHashMap<>();
        if (coverage != null) {
            queueRepository.countByGeneration(coverage.generationId())
                    .forEach(count -> queue.put(count.getStatus(), count.getCount()));
        }

        var quotaStatus = quotaService.status();
        AdrIndexingStatusResponse.Quota quota = quotaStatus == null ? null : new AdrIndexingStatusResponse.Quota(
                quotaStatus.provider(), quotaStatus.scopeId(),
                quotaStatus.state() == null ? null : quotaStatus.state().name(),
                quotaStatus.eligibleAfter(), quotaStatus.automaticProbeAttempts(),
                quotaStatus.manualResumeRequired(), quotaStatus.lastErrorCategory());

        return new AdrIndexingStatusResponse(repositoryId, coverage, Map.copyOf(queue), quota);
    }
}
