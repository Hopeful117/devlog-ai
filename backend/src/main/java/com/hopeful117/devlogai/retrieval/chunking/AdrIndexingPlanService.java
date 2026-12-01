package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.AdrRepositoryDocumentInventory;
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
    private final AdrRepositoryDocumentInventory inventory;
    private final AdrChunkPlanner planner;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;

    public AdrIndexingPlanService(AdrIndexingAdminService adminService, AdrRepositoryDocumentInventory inventory,
            AdrChunkPlanner planner, VectorSpaceIdentityResolver vectorSpaceResolver) {
        this.adminService = adminService;
        this.inventory = inventory;
        this.planner = planner;
        this.vectorSpaceResolver = vectorSpaceResolver;
    }

    public AdrIndexingPlanResponse plan(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        var target = adminService.resolveTarget(principal, projectId, sourceId);
        UUID repositoryId = target.source().getId();
        var result = inventory.inventory(projectId, repositoryId, target.revision());
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        AdrChunkPlan plan = planner.plan(projectId, repositoryId, vectorSpaceId, result.chunksBySource());
        var budgets = planner.budgets();
        return new AdrIndexingPlanResponse(repositoryId, target.revision(), plan.chunkerVersion(),
                plan.documents(), plan.totalChunks(), plan.maxChunksPerDocument(), plan.reusableChunks(),
                plan.providerCalls(), vectorSpaceId != null,
                budgets.maxChunksPerDocument(), budgets.maxChunksPerGeneration(),
                budgets.maxProviderCallsPerGeneration(), plan.verdict().name(), plan.verdictReason(),
                plan.digest());
    }
}
