package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.CoreCallPolicy;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpError;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.ai.mcp.annotation.McpToolParam;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.lang.Nullable;
import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.Set;

/**
 * Story 0270 Phase A3: agent-drivable ADR indexing activation.
 *
 * <p>Every tool forwards the caller's own bearer token to an existing backend
 * endpoint. The backend keeps enforcing project ownership, the admin-trigger
 * gate and the quota operator authority; the MCP server adds no privilege and
 * holds no secret. Mutating tools rely on the MCP client's tool-call approval
 * as the human confirmation gate.
 */
@Component
public class AdrIndexingActivationTool {

    private static final Set<String> RESUME_REASONS =
            Set.of("OPERATOR_REVIEWED", "PROVIDER_STATUS_CONFIRMED", "CREDENTIAL_CONFIGURATION_VERIFIED");

    private final DevlogAdminClient adminClient;
    private final IndexingToolCalls calls;

    public AdrIndexingActivationTool(DevlogAdminClient adminClient, ResourceSupport support,
            McpAuthenticatedPrincipalProvider principalProvider) {
        this.adminClient = adminClient;
        this.calls = new IndexingToolCalls(support, principalProvider);
    }

    @McpTool(
            name = "get_adr_indexing_readiness",
            description = "Read-only activation readiness of Gemini-backed ADR indexing for a project's "
                    + "repository source: READY or BLOCKED with each named check (vector space, AI Engine "
                    + "descriptor, credential presence, requested model, project-wide channel off, quota "
                    + "scope, content guard, plan budget). Never calls an embedding provider.")
    public String getAdrIndexingReadiness(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "reading ADR indexing readiness",
                target -> adminClient.adrIndexingReadinessAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "plan_adr_indexing",
            description = "Read-only dry run of ADR indexing at the authoritative ingested revision: documents, "
                    + "deterministic chunks, reusable chunks, planned provider calls, budget verdict, content "
                    + "guard findings and plan digest. Queues nothing. Never calls an embedding provider. "
                    + "Requires ADR indexing and its admin trigger to be enabled.")
    public String planAdrIndexing(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "planning ADR indexing",
                target -> adminClient.adrIndexingPlanAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "start_adr_indexing",
            description = "Schedules ADR indexing for a project's repository source at its authoritative ingested "
                    + "revision. This triggers real embedding provider calls (one per planned chunk) once the "
                    + "generation is accepted within budget. A failed generation is replaced by a new one; one that is "
                    + "pending or running is returned as it is. Requires human approval (tool-call confirmation). "
                    + "Call get_adr_indexing_readiness and plan_adr_indexing first.")
    public String startAdrIndexing(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "starting ADR indexing",
                target -> adminClient.startAdrIndexingAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "get_adr_indexing_status",
            description = "Read-only ADR indexing status for a project's repository source: coverage (status, "
                    + "generation, revision, chunker, vector space, expected/indexed documents and chunks, "
                    + "planned provider calls, last error), queue totals by status for the current generation, "
                    + "and the embedding quota scope state. coverage is the latest generation, possibly a failed "
                    + "candidate; activeCoverage is the generation used by searches, or null when the index cannot be "
                    + "used. Never calls an embedding provider.")
    public String getAdrIndexingStatus(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "reading ADR indexing status",
                target -> adminClient.adrIndexingStatusAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "resume_embedding_quota",
            description = "Authorizes one exclusive manual recovery probe for a suspended embedding quota scope "
                    + "(Story 0267). Requires human approval (tool-call confirmation). The backend accepts a human "
                    + "operator with the embedding quota operator authority, or the configured MCP agent principal "
                    + "only when devlog.retrieval.embedding.quota.agent-resume-enabled is on (opt-in, default off).")
    public String resumeEmbeddingQuota(
            @McpToolParam(description = "Reason: OPERATOR_REVIEWED, PROVIDER_STATUS_CONFIRMED or "
                    + "CREDENTIAL_CONFIGURATION_VERIFIED", required = true)
            String reason,
            McpSyncRequestContext requestContext) {
        if (reason == null || !RESUME_REASONS.contains(reason)) {
            throw ResourceSupport.invalidParams("reason must be one of " + RESUME_REASONS);
        }
        String token = calls.requireToken(requestContext);
        try {
            return adminClient.resumeEmbeddingQuotaAuthenticated(token, Map.of("reason", reason));
        } catch (McpError error) {
            throw error;
        } catch (Exception exception) {
            throw CoreCallPolicy.map(exception, "Embedding quota resume was rejected", false,
                    "resuming embedding quota");
        }
    }
}
