package hopefull117.devlogai_mcp.mcp_server.tool;

import tools.jackson.databind.ObjectMapper;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogResourceClient;
import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpError;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.HttpClientErrorException;

import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/** Story 0270 Phase A3: every ADR activation operation is agent-drivable through MCP. */
class AdrIndexingActivationToolTest {

    private static final String SLUG = "devlog-ai";
    private static final UUID PROJECT_ID = UUID.fromString("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee");
    private static final UUID SOURCE_ID = UUID.fromString("11111111-2222-3333-4444-555555555555");
    private static final UUID OTHER_SOURCE = UUID.fromString("99999999-2222-3333-4444-555555555555");
    private static final String TOKEN = "Bearer caller-token";

    private final DevlogProjectContextClient projectContextClient = mock(DevlogProjectContextClient.class);
    private final DevlogResourceClient resourceClient = mock(DevlogResourceClient.class);
    private final DevlogAdminClient adminClient = mock(DevlogAdminClient.class);
    private final ResourceSupport support = new ResourceSupport(projectContextClient, resourceClient, new ObjectMapper());
    private AdrIndexingActivationTool tool;

    private static McpAuthenticatedPrincipalProvider principal(String token) {
        return () -> Optional.of(new McpAuthenticatedPrincipalProvider.McpPrincipal(
                "owner", McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", token, ""));
    }

    @BeforeEach
    void setUp() {
        when(projectContextClient.getProjectContext(SLUG)).thenReturn(
                new ProjectContext(PROJECT_ID, SLUG, "DevLog AI", "", "ACTIVE", List.of()));
        when(resourceClient.listProjectSources(PROJECT_ID)).thenReturn(
                "[{\"id\":\"" + SOURCE_ID + "\",\"active\":true},{\"id\":\"" + OTHER_SOURCE + "\",\"active\":false}]");
        tool = new AdrIndexingActivationTool(adminClient, support, principal(TOKEN));
    }

    @Test
    void readinessForwardsCallerTokenToTheSingleActiveSource() {
        when(adminClient.adrIndexingReadinessAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID))
                .thenReturn("{\"status\":\"READY\"}");

        assertThat(tool.getAdrIndexingReadiness(SLUG, null, null)).contains("READY");
        verify(adminClient).adrIndexingReadinessAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID);
    }

    @Test
    void planStartAndStatusForwardTheExplicitSource() {
        when(adminClient.adrIndexingPlanAuthenticated(TOKEN, PROJECT_ID, OTHER_SOURCE)).thenReturn("{\"totalChunks\":244}");
        when(adminClient.startAdrIndexingAuthenticated(TOKEN, PROJECT_ID, OTHER_SOURCE)).thenReturn("{\"status\":\"ACCEPTED\"}");
        when(adminClient.adrIndexingStatusAuthenticated(TOKEN, PROJECT_ID, OTHER_SOURCE)).thenReturn("{\"coverage\":null}");

        assertThat(tool.planAdrIndexing(SLUG, OTHER_SOURCE.toString(), null)).contains("244");
        assertThat(tool.startAdrIndexing(SLUG, OTHER_SOURCE.toString(), null)).contains("ACCEPTED");
        assertThat(tool.getAdrIndexingStatus(SLUG, OTHER_SOURCE.toString(), null)).contains("coverage");
        verify(adminClient).startAdrIndexingAuthenticated(TOKEN, PROJECT_ID, OTHER_SOURCE);
    }

    @Test
    void ambiguousOrMissingActiveSourceIsAnExplicitError() {
        when(resourceClient.listProjectSources(PROJECT_ID)).thenReturn(
                "[{\"id\":\"" + SOURCE_ID + "\",\"active\":true},{\"id\":\"" + OTHER_SOURCE + "\",\"active\":true}]");
        assertThatThrownBy(() -> tool.getAdrIndexingStatus(SLUG, null, null)).isInstanceOf(McpError.class);

        when(resourceClient.listProjectSources(PROJECT_ID)).thenReturn("[]");
        assertThatThrownBy(() -> tool.getAdrIndexingStatus(SLUG, null, null)).isInstanceOf(McpError.class);
        verifyNoInteractions(adminClient);
    }

    @Test
    void invalidSourceIdAndMissingTokenAreRejectedBeforeAnyBackendCall() {
        assertThatThrownBy(() -> tool.planAdrIndexing(SLUG, "not-a-uuid", null)).isInstanceOf(McpError.class);
        var anonymous = new AdrIndexingActivationTool(adminClient, support, () -> Optional.empty());
        assertThatThrownBy(() -> anonymous.startAdrIndexing(SLUG, null, null)).isInstanceOf(McpError.class);
        assertThatThrownBy(() -> new AdrIndexingActivationTool(adminClient, support, principal(" "))
                .getAdrIndexingReadiness(SLUG, null, null)).isInstanceOf(McpError.class);
        verifyNoInteractions(adminClient);
    }

    @Test
    void backendAuthorizationFailuresAreMappedToMcpErrors() {
        when(adminClient.startAdrIndexingAuthenticated(any(), any(), any())).thenThrow(
                HttpClientErrorException.create(HttpStatus.CONFLICT, "Conflict", null,
                        "{\"message\":\"Targeted ADR indexing is disabled\"}".getBytes(StandardCharsets.UTF_8),
                        StandardCharsets.UTF_8));

        assertThatThrownBy(() -> tool.startAdrIndexing(SLUG, null, null)).isInstanceOf(McpError.class);
    }

    @Test
    void resumeValidatesReasonAndForwardsCallerToken() {
        when(adminClient.resumeEmbeddingQuotaAuthenticated(TOKEN, Map.of("reason", "OPERATOR_REVIEWED")))
                .thenReturn("{\"state\":\"SUSPENDED\",\"manualResumeAuthorized\":true}");

        assertThat(tool.resumeEmbeddingQuota("OPERATOR_REVIEWED", null)).contains("manualResumeAuthorized");
        assertThatThrownBy(() -> tool.resumeEmbeddingQuota("FORCE", null)).isInstanceOf(McpError.class);
        verify(adminClient).resumeEmbeddingQuotaAuthenticated(TOKEN, Map.of("reason", "OPERATOR_REVIEWED"));
    }

    @Test
    void mutatingToolsDeclareTheHumanApprovalGateAndReadToolsDoNot() {
        Map<String, String> descriptions = new java.util.HashMap<>();
        for (Method method : AdrIndexingActivationTool.class.getDeclaredMethods()) {
            McpTool annotation = method.getAnnotation(McpTool.class);
            if (annotation != null) descriptions.put(annotation.name(), annotation.description());
        }

        assertThat(descriptions).containsOnlyKeys("get_adr_indexing_readiness", "plan_adr_indexing",
                "start_adr_indexing", "get_adr_indexing_status", "resume_embedding_quota");
        assertThat(descriptions.get("start_adr_indexing")).contains("Requires human approval (tool-call confirmation)");
        assertThat(descriptions.get("resume_embedding_quota")).contains("Requires human approval (tool-call confirmation)");
        assertThat(Arrays.asList("get_adr_indexing_readiness", "plan_adr_indexing", "get_adr_indexing_status"))
                .allSatisfy(name -> assertThat(descriptions.get(name))
                        .contains("Never calls an embedding provider")
                        .doesNotContain("Requires human approval"));
    }
}
