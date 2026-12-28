package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.service.CoreCallPolicy;
import io.modelcontextprotocol.spec.McpError;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.ai.mcp.annotation.McpToolParam;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.lang.Nullable;
import org.springframework.stereotype.Component;

/**
 * Triggers a deterministic history import for the active Git source of a
 * registered DevLog project. Required before {@code search_project_history},
 * {@code devlog_story_agent}, or {@code get_engineering_context} can return
 * results for a project that was just registered via {@code register_project}.
 */
@Component
public class SyncProjectHistoryTool {

    private static final String OPERATION = "project history import";
    /** Core has no import status, so stored commits are the only observable state. */
    private static final String RECONCILIATION = "search_project_history shows which commits are stored now; "
            + "a missing commit does not prove that the import failed. Ask the user before starting another import.";

    private final DevlogAdminClient adminClient;
    private final ResourceSupport support;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    public SyncProjectHistoryTool(DevlogAdminClient adminClient, ResourceSupport support) {
        this(adminClient, support, null);
    }

    @Autowired
    public SyncProjectHistoryTool(
            DevlogAdminClient adminClient,
            ResourceSupport support,
            McpAuthenticatedPrincipalProvider principalProvider) {
        this.adminClient = adminClient;
        this.support = support;
        this.principalProvider = principalProvider;
    }

    @McpTool(
            name = "sync_project_history",
            description = "Triggers a Git history import for a DevLog project's active repository source. "
                    + "Must be called after register_project before search_project_history, "
                    + "devlog_story_agent, or get_engineering_context can return results. "
                    + "Returns the import result including the number of commits imported. "
                    + "Without a revision, a successful import also brings DevLog up to date with the default branch, "
                    + "and enabled indexes then follow: with ADR indexing enabled, changed ADR text is sent to the "
                    + "embedding provider. The checkpoint field says what happened: ADVANCED, UNCHANGED, "
                    + "NOT_APPLICABLE (a revision was named), DIVERGED (rewritten history, "
                    + "checkpoint kept) or FAILED (commits stored, importing again is safe). "
                    + "A long import can outlast the connection: OPERATION_OUTCOME_UNKNOWN means it may still "
                    + "be running or already finished, so do not repeat it automatically."
    )
    public String syncProjectHistory(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,

            @McpToolParam(description = "Git revision (branch name, tag, or SHA) to import up to. "
                    + "Defaults to the source's configured default branch when not provided. "
                    + "Naming one, even the default branch, never moves the checkpoint.",
                    required = false)
            @Nullable String revision,

            McpSyncRequestContext requestContext
    ) {
        if (principalProvider != null) {
            var principal = principalProvider.currentPrincipal(requestContext).orElse(null);
            if (principal != null && principal.bearerToken() != null && !principal.bearerToken().isBlank()) {
                return doSync(projectSlug, revision, principal.bearerToken(), requestContext);
            }
        }
        throw ResourceSupport.unauthenticated("Authentication is required to sync project history");
    }

    private String doSync(String projectSlug, @Nullable String revision, String authorization,
            McpSyncRequestContext requestContext) {
        var projectId = support.requireProjectId(projectSlug, requestContext);
        var repositoryId = support.requireActiveSourceId(projectId, projectSlug, requestContext);
        try {
            String result = adminClient.importProjectHistoryAuthenticated(authorization, repositoryId, revision);
            if (result == null || result.isBlank()) throw CoreCallPolicy.outcomeUnknown(OPERATION, RECONCILIATION);
            return result;
        } catch (McpError error) {
            throw error;
        } catch (Exception exception) {
            throw CoreCallPolicy.mapMutation(exception,
                    "Project '%s' not found or access denied".formatted(projectSlug),
                    OPERATION, RECONCILIATION);
        }
    }
}
