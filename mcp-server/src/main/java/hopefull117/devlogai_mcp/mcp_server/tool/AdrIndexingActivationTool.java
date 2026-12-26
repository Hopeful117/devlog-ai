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
import java.util.UUID;
import java.util.function.Function;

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
    private final ResourceSupport support;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    public AdrIndexingActivationTool(DevlogAdminClient adminClient, ResourceSupport support,
            McpAuthenticatedPrincipalProvider principalProvider) {
        this.adminClient = adminClient;
        this.support = support;
        this.principalProvider = principalProvider;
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
        return call(projectSlug, sourceId, requestContext, "reading ADR indexing readiness",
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
        return call(projectSlug, sourceId, requestContext, "planning ADR indexing",
                target -> adminClient.adrIndexingPlanAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "start_adr_indexing",
            description = "Schedules ADR indexing for a project's repository source at its authoritative ingested "
                    + "revision. This triggers real embedding provider calls (one per planned chunk) once the "
                    + "generation is accepted within budget. Requires human approval (tool-call confirmation). "
                    + "Call get_adr_indexing_readiness and plan_adr_indexing first.")
    public String startAdrIndexing(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return call(projectSlug, sourceId, requestContext, "starting ADR indexing",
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
        return call(projectSlug, sourceId, requestContext, "reading ADR indexing status",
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
        String token = requireToken(requestContext);
        try {
            return adminClient.resumeEmbeddingQuotaAuthenticated(token, Map.of("reason", reason));
        } catch (McpError error) {
            throw error;
        } catch (Exception exception) {
            throw CoreCallPolicy.map(exception, "Embedding quota resume was rejected", false,
                    "resuming embedding quota");
        }
    }

    private record Target(String token, UUID projectId, UUID sourceId) {
    }

    private String call(String projectSlug, @Nullable String sourceId, McpSyncRequestContext requestContext,
            String operation, Function<Target, String> backendCall) {
        String token = requireToken(requestContext);
        UUID projectId = support.requireProjectId(projectSlug, requestContext);
        UUID repositoryId = resolveSource(projectId, projectSlug, sourceId, requestContext);
        try {
            return backendCall.apply(new Target(token, projectId, repositoryId));
        } catch (McpError error) {
            throw error;
        } catch (Exception exception) {
            throw CoreCallPolicy.map(exception,
                    "Project '%s' or source not found, or access denied".formatted(projectSlug), false, operation);
        }
    }

    private UUID resolveSource(UUID projectId, String projectSlug, @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        if (sourceId == null || sourceId.isBlank()) {
            return support.requireActiveSourceId(projectId, projectSlug, requestContext);
        }
        try {
            return UUID.fromString(sourceId.trim());
        } catch (IllegalArgumentException invalid) {
            throw ResourceSupport.invalidParams("sourceId must be a UUID");
        }
    }

    private String requireToken(McpSyncRequestContext requestContext) {
        return principalProvider.currentPrincipal(requestContext)
                .map(McpAuthenticatedPrincipalProvider.McpPrincipal::bearerToken)
                .filter(token -> token != null && !token.isBlank())
                .orElseThrow(() -> ResourceSupport.unauthenticated("Authenticated bearer token is required"));
    }
}
