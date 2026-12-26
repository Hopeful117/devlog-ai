package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import org.springframework.stereotype.Service;

import java.util.UUID;

/**
 * Read-only dry run of ADR indexing (Story 0269 D6, P7): inventory, chunk plan
 * and budget verdict for the authoritative revision. Queues nothing, writes
 * nothing and has no dependency on the embedding client.
 */
@Service
public class AdrIndexingPlanService {

    private final AdrIndexingAdminService adminService;
    private final RepositoryDocumentInventory inventory;
    private final DocumentChunkPlanner planner;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;

    public AdrIndexingPlanService(AdrIndexingAdminService adminService, RepositoryDocumentInventory inventory,
            DocumentChunkPlanner planner, VectorSpaceIdentityResolver vectorSpaceResolver) {
        this.adminService = adminService;
        this.inventory = inventory;
        this.planner = planner;
        this.vectorSpaceResolver = vectorSpaceResolver;
    }

    public AdrIndexingPlanResponse plan(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        // Story 0270 A3b: the dry run is read access, but still requires the admin trigger gate.
        var target = adminService.resolveTarget(principal, projectId, sourceId, true,
                AdrIndexingAdminService.Access.READ);
        return planFor(DocumentCorpus.ADR, projectId, target.source().getId(), target.revision());
    }

    /** Unguarded plan computation; callers must have authorized the target first. */
    public AdrIndexingPlanResponse planFor(DocumentCorpus corpus, UUID projectId, UUID repositoryId, String revision) {
        var result = inventory.inventory(corpus, projectId, repositoryId, revision);
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        DocumentChunkPlan plan = planner.plan(corpus, projectId, repositoryId, vectorSpaceId, result.chunksBySource());
        var budgets = planner.budgets(corpus);
        return new AdrIndexingPlanResponse(repositoryId, revision, plan.chunkerVersion(),
                plan.documents(), plan.totalChunks(), plan.maxChunksPerDocument(), plan.reusableChunks(),
                plan.providerCalls(), vectorSpaceId != null,
                budgets.maxChunksPerDocument(), budgets.maxChunksPerGeneration(),
                budgets.maxProviderCallsPerGeneration(), plan.verdict().name(), plan.verdictReason(),
                plan.digest(), plan.contentGuardFindings());
    }
}
