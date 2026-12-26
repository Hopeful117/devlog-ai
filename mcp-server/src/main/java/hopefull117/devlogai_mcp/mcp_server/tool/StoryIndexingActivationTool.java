package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.ai.mcp.annotation.McpToolParam;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.lang.Nullable;
import org.springframework.stereotype.Component;

/**
 * Story 0313: readiness, start and status of the Engineering Story index. These are tools of their
 * own so that a client which always allows {@code start_adr_indexing} never allows sending Stories.
 */
@Component
public class StoryIndexingActivationTool {

    private final DevlogAdminClient adminClient;
    private final IndexingToolCalls calls;

    public StoryIndexingActivationTool(DevlogAdminClient adminClient, ResourceSupport support,
            McpAuthenticatedPrincipalProvider principalProvider) {
        this.adminClient = adminClient;
        this.calls = new IndexingToolCalls(support, principalProvider);
    }

    @McpTool(
            name = "get_story_indexing_readiness",
            description = "Read-only readiness of Engineering Story indexing for a project's repository source: READY or "
                    + "BLOCKED with each named check, and the plan (documents, chunks, provider calls, content guard "
                    + "findings). Works while Story indexing is disabled. Never calls an embedding provider.")
    public String getStoryIndexingReadiness(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "reading Story indexing readiness",
                target -> adminClient.storyIndexingReadinessAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "start_story_indexing",
            description = "Starts an index of the project's Engineering Stories at the authoritative ingested revision. "
                    + "This sends the text of the repository's Story documents to the configured embedding provider, "
                    + "one call per new chunk. The authorization given for ADRs does not cover Stories. Requires human "
                    + "approval (tool-call confirmation). Refused while Story indexing is disabled. Call "
                    + "get_story_indexing_readiness first.")
    public String startStoryIndexing(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "starting Story indexing",
                target -> adminClient.startStoryIndexingAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }

    @McpTool(
            name = "get_story_indexing_status",
            description = "Read-only status of the Engineering Story index for a project's repository source: latest "
                    + "generation, activeCoverage used by searches (null when there is none), queue totals and "
                    + "embedding quota state. explicitStartRequired is true when imports will not build or refresh the "
                    + "index until start_story_indexing is called. Never calls an embedding provider.")
    public String getStoryIndexingStatus(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "Repository source UUID; defaults to the project's single active source",
                    required = false)
            @Nullable String sourceId,
            McpSyncRequestContext requestContext) {
        return calls.call(projectSlug, sourceId, requestContext, "reading Story indexing status",
                target -> adminClient.storyIndexingStatusAuthenticated(
                        target.token(), target.projectId(), target.sourceId()));
    }
}
