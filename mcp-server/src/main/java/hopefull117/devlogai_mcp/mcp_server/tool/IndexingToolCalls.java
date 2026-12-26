package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.CoreCallPolicy;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpError;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.lang.Nullable;

import java.util.UUID;
import java.util.function.Function;

/** Resolves the caller's token, project and source, then forwards one indexing call to the backend. */
final class IndexingToolCalls {

    private final ResourceSupport support;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    IndexingToolCalls(ResourceSupport support, McpAuthenticatedPrincipalProvider principalProvider) {
        this.support = support;
        this.principalProvider = principalProvider;
    }

    record Target(String token, UUID projectId, UUID sourceId) {
    }

    String call(String projectSlug, @Nullable String sourceId, McpSyncRequestContext requestContext,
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

    String requireToken(McpSyncRequestContext requestContext) {
        return principalProvider.currentPrincipal(requestContext)
                .map(McpAuthenticatedPrincipalProvider.McpPrincipal::bearerToken)
                .filter(token -> token != null && !token.isBlank())
                .orElseThrow(() -> ResourceSupport.unauthenticated("Authenticated bearer token is required"));
    }
}
