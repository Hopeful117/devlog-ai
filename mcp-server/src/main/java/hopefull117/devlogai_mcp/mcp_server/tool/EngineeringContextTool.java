package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogDocumentaryContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.ai.mcp.annotation.McpArg;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.lang.Nullable;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

import java.util.List;
import java.util.UUID;

@Component
public class EngineeringContextTool {
    static final int DEFAULT_MAX_CHARS = 25_000;
    private static final String TRUNCATION_WARNING = "RESPONSE_SIZE_TRUNCATED";

    private final DevlogProjectContextClient devlogProjectContextClient;
    private final ObjectMapper objectMapper;
    private final McpAuthenticatedPrincipalProvider principalProvider;
    private final DevlogDocumentaryContextClient documentaryClient;

    public EngineeringContextTool(
            DevlogProjectContextClient devlogProjectContextClient,
            ObjectMapper objectMapper) {
        this(devlogProjectContextClient, objectMapper, null);
    }

    public EngineeringContextTool(
            DevlogProjectContextClient devlogProjectContextClient,
            ObjectMapper objectMapper,
            McpAuthenticatedPrincipalProvider principalProvider) {
        this(devlogProjectContextClient, objectMapper, principalProvider, null);
    }

    @org.springframework.beans.factory.annotation.Autowired
    public EngineeringContextTool(
            DevlogProjectContextClient devlogProjectContextClient,
            ObjectMapper objectMapper,
            McpAuthenticatedPrincipalProvider principalProvider,
            DevlogDocumentaryContextClient documentaryClient) {
        this.devlogProjectContextClient = devlogProjectContextClient;
        this.objectMapper = objectMapper;
        this.principalProvider = principalProvider;
        this.documentaryClient = documentaryClient;
    }
    public String getEngineeringContext(
            @McpArg(
                    description = "Slug identifying the DevLog project",
                    required = true
            )
            String projectSlug,

            @McpArg(
                    description = "Engineering task or investigation for which relevant context is requested",
                    required = true
            )
            String intent,

            @McpArg(
                    description = "Optional file paths to narrow evidence scope",
                    required = false
            )
            List<String> files,

            @McpArg(
                    description = "Optional Engineering Story UUID to scope context to story commit window",
                    required = false
            )
             @Nullable UUID storyId
     ) {
        if (principalProvider == null) {
            EngineeringContext engineeringContext = devlogProjectContextClient.getEngineeringContext(
                    projectSlug, intent, files, storyId);
            return boundedJson(objectMapper.writeValueAsString(engineeringContext));
        }
        return getEngineeringContext(projectSlug, intent, files, storyId, null, null, null);
    }

    /** Pre-Story 0271 signature, kept for existing callers: no question, no pinned revision. */
    public String getEngineeringContext(
            String projectSlug,
            String intent,
            List<String> files,
            @Nullable UUID storyId,
            McpSyncRequestContext requestContext
    ) {
        return getEngineeringContext(projectSlug, intent, files, storyId, null, null, requestContext);
    }

    @McpTool(
            name = "get_engineering_context",
            description = "Returns relevant engineering context for a project and engineering intent. "
                    + "Pass `question` to enable question-driven ADR discovery (lexical and semantic), "
                    + "and `revision` (full commit SHA) to pin the repository revision. A revision "
                    + "mentioned only inside `intent` or `question` is not used."
    )
    public String getEngineeringContext(
            String projectSlug,
            String intent,
            List<String> files,
            @Nullable UUID storyId,
            @McpArg(description = "Optional natural-language question driving ADR document discovery",
                    required = false) @Nullable String question,
            @McpArg(description = "Optional full commit SHA (40 or 64 hex) pinning the repository revision",
                    required = false) @Nullable String revision,
            McpSyncRequestContext requestContext
    ) {
        var principal = principalProvider.currentPrincipal(requestContext)
                .orElseThrow(() -> ResourceSupport.unauthenticated("Authentication is required"));
        if (principal.bearerToken() == null || principal.bearerToken().isBlank()) {
            throw ResourceSupport.unauthenticated("Authenticated bearer token is required");
        }
        boolean questionOrRevision = (question != null && !question.isBlank())
                || (revision != null && !revision.isBlank());
        EngineeringContext engineeringContext = questionOrRevision
                ? devlogProjectContextClient.getEngineeringContextAuthenticatedWithQuestion(
                        projectSlug, intent, files, storyId, question, revision,
                        principal.bearerToken(), principal.delegationToken())
                : devlogProjectContextClient.getEngineeringContextAuthenticated(
                        projectSlug,
                        intent,
                        files,
                        storyId,
                        principal.bearerToken(),
                        principal.delegationToken()
                );

        return boundedJson(objectMapper.writeValueAsString(engineeringContext));
    }

    @McpTool(name = "get_documentary_engineering_context",
            description = "Strict documentary lookup without generation, embedding, analysis, investigation, "
                    + "ingestion or indexing. Never fall back to get_engineering_context for strict requests. "
                    + "Pass `files` for documents you need: `delivery.requestedFiles` reports what happened to each. "
                    + "A document named only inside `intent` or `question` is not tracked.")
    public String getDocumentaryEngineeringContext(
            String projectSlug, String intent,
            @McpArg(required = false) @Nullable List<String> files,
            @McpArg(required = false) @Nullable UUID storyId,
            @McpArg(required = false) @Nullable String question,
            @McpArg(required = false) @Nullable String revision,
            @McpArg(description = "Required execution constraint: DOCUMENTARY_STRICT") String executionMode,
            McpSyncRequestContext requestContext
    ) {
        if (!DocumentaryEngineeringContext.MODE.equals(executionMode)) {
            return DocumentaryContextDelivery.error("INVALID_EXECUTION_MODE");
        }
        if (documentaryClient == null || principalProvider == null) {
            return DocumentaryContextDelivery.error("STRICT_MODE_UNSUPPORTED");
        }
        var principal = principalProvider.currentPrincipal(requestContext).orElse(null);
        if (principal == null || principal.bearerToken() == null || principal.bearerToken().isBlank()) {
            return DocumentaryContextDelivery.error("UNAUTHENTICATED");
        }
        try {
            var response = documentaryClient.lookup(projectSlug, executionMode, intent, files, storyId, question, revision,
                    principal.bearerToken(), principal.delegationToken());
            if (response == null || !DocumentaryEngineeringContext.Execution.STRICT.equals(response.execution())
                    || response.context() == null || response.context().project() == null
                    || !projectSlug.equals(response.context().project().slug())
                    || response.resolvedRevision() == null
                    || (revision != null && !revision.isBlank() && (!revision.strip().equalsIgnoreCase(response.resolvedRevision())
                            || !revision.strip().equalsIgnoreCase(response.requestedRevision())))) {
                return DocumentaryContextDelivery.error("STRICT_MODE_UNCONFIRMED");
            }
            return new DocumentaryContextDelivery(objectMapper).serialize(response, files);
        } catch (org.springframework.web.client.RestClientResponseException failure) {
            return DocumentaryContextDelivery.upstreamError(failure, objectMapper);
        } catch (RuntimeException failure) {
            return DocumentaryContextDelivery.error("STRICT_LOOKUP_UNAVAILABLE");
        }
    }

    String boundedJson(String json) {
        if (json.length() <= DEFAULT_MAX_CHARS) {
            return json;
        }
        try {
            ObjectNode root = (ObjectNode) objectMapper.readTree(json);
            trimArray(root, "evidence");
            trimArray(root, "sections");
            json = objectMapper.writeValueAsString(root);
            JsonNode metadataNode = root.path("metadata");
            if (!metadataNode.isMissingNode() && metadataNode.isObject()) {
                ObjectNode metadata = (ObjectNode) metadataNode;
                JsonNode warningsNode = metadata.path("warnings");
                ArrayNode warnings = warningsNode.isArray()
                        ? (ArrayNode) warningsNode
                        : metadata.putArray("warnings");
                warnings.add(TRUNCATION_WARNING);
                json = objectMapper.writeValueAsString(root);
            }
        } catch (Exception e) {
            return json.substring(0, DEFAULT_MAX_CHARS) + "\n...[response truncated]";
        }
        return json;
    }

    private void trimArray(ObjectNode root, String field) throws Exception {
        JsonNode node = root.path(field);
        if (!node.isArray()) {
            return;
        }
        ArrayNode array = (ArrayNode) node;
        while (objectMapper.writeValueAsString(root).length() > DEFAULT_MAX_CHARS && array.size() > 0) {
            array.remove(array.size() - 1);
        }
    }
}
