package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import org.springframework.beans.factory.annotation.Autowired;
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
    private final RetrievalCorpusGenerationRepository generationRepository;
    private final RetrievalIndexingQueueRepository queueRepository;
    private final EmbeddingQuotaScopeService quotaService;
    private final DocumentChunkRepository chunkRepository;
    private final CorpusIndexingRunService runService;

    public AdrIndexingStatusService(AdrIndexingAdminService adminService,
            RetrievalCorpusGenerationRepository generationRepository,
            RetrievalIndexingQueueRepository queueRepository,
            EmbeddingQuotaScopeService quotaService, DocumentChunkRepository chunkRepository,
            CorpusIndexingRunService runService) {
        this.adminService = adminService;
        this.generationRepository = generationRepository;
        this.queueRepository = queueRepository;
        this.quotaService = quotaService;
        this.chunkRepository = chunkRepository;
        this.runService = runService;
    }

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    public AdrIndexingStatusResponse status(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return status(DocumentCorpus.ADR, principal, projectId, sourceId);
    }

    public AdrIndexingStatusResponse status(DocumentCorpus corpus, AuthenticatedPrincipal principal,
            UUID projectId, UUID sourceId) {
        UUID repositoryId = adminService.requireOwnedSource(corpus, principal, projectId, sourceId).getId();

        // Story 0329: a generation of another root is not reported: nothing uses it.
        DocumentRoots roots = documentRoots.rootsFor(repositoryId);
        var active = generationRepository.findActive(projectId, repositoryId, corpus)
                .filter(generation -> generation.builtFor(corpus, roots))
                .map(AdrIndexingStatusService::coverage).orElse(null);
        var coverage = generationRepository.findCandidate(projectId, repositoryId, corpus)
                .filter(generation -> generation.builtFor(corpus, roots))
                .map(AdrIndexingStatusService::coverage).orElse(active);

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

        return new AdrIndexingStatusResponse(repositoryId, coverage, Map.copyOf(queue), quota, active,
                chunkRepository.countSuperseded(corpus, projectId, repositoryId),
                corpus == DocumentCorpus.ADR ? null
                        : runService.explicitStartRequired(corpus, projectId, repositoryId));
    }

    private static AdrIndexingStatusResponse.Coverage coverage(RetrievalCorpusGeneration row) {
        return new AdrIndexingStatusResponse.Coverage(
                row.getGenerationId(), row.getStatus(), row.getTargetRevision(), row.getChunkerVersion(),
                row.getVectorSpaceId(), row.getExpectedDocuments(), row.getIndexedDocuments(),
                row.getFailedDocuments(), row.getExpectedChunks(), row.getIndexedChunks(),
                row.getPlannedProviderCalls(), row.getStartedAt(), row.getCompletedAt(),
                row.getLastError());
    }
}
