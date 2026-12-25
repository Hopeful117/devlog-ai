package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogResourceClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpError;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.NullSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.http.HttpHeaders;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientResponseException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.net.ConnectException;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.catchThrowableOfType;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ProjectBaselineToolTest {
    private static final String SLUG = "devlog-ai";
    private static final UUID PROJECT_ID = UUID.fromString("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee");
    private static final UUID SOURCE_ID = UUID.fromString("11111111-2222-3333-4444-555555555555");
    private static final UUID ANALYSIS_ID = UUID.fromString("99999999-8888-7777-6666-555555555555");

    private final DevlogProjectContextClient projectContextClient = mock(DevlogProjectContextClient.class);
    private final DevlogResourceClient resourceClient = mock(DevlogResourceClient.class);
    private final DevlogAdminClient adminClient = mock(DevlogAdminClient.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ResourceSupport support = new ResourceSupport(projectContextClient, resourceClient, objectMapper);

    @BeforeEach
    void resolveProject() {
        when(projectContextClient.getProjectContext(SLUG)).thenReturn(
                new ProjectContext(PROJECT_ID, SLUG, "DevLog AI", "DevLog", "ACTIVE", List.of()));
        when(resourceClient.listProjectSources(PROJECT_ID)).thenReturn(
                "[{\"id\":\"" + SOURCE_ID + "\",\"active\":true}]");
    }

    private ProjectBaselineTool tool(McpAuthenticatedPrincipalProvider provider) {
        return new ProjectBaselineTool(adminClient, support, provider, objectMapper);
    }

    private static McpAuthenticatedPrincipalProvider authenticated() {
        return () -> Optional.of(new McpAuthenticatedPrincipalProvider.McpPrincipal(
                "agent", McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer test", ""));
    }

    @Test
    void refreshStartsAnUnderstandingExecutionForTheActiveSource() {
        when(adminClient.executeProjectUnderstandingAuthenticated(
                "Bearer test", PROJECT_ID, Map.of("sourceId", SOURCE_ID.toString())))
                .thenReturn("{\"analysisId\":\"" + ANALYSIS_ID + "\",\"outcome\":\"STARTED\"}");

        String result = tool(authenticated()).refreshProjectBaseline(SLUG, null, null);

        assertThat(result).contains("STARTED").contains(ANALYSIS_ID.toString());
    }

    @Test
    void refreshForwardsTheTargetRevision() {
        when(adminClient.executeProjectUnderstandingAuthenticated("Bearer test", PROJECT_ID,
                Map.of("sourceId", SOURCE_ID.toString(), "targetRevision", "abc123")))
                .thenReturn("{\"outcome\":\"REUSED\"}");

        assertThat(tool(authenticated()).refreshProjectBaseline(SLUG, " abc123 ", null)).contains("REUSED");
    }

    @Test
    void statusReturnsTheBoundedAnalysisAndFreshness() {
        when(adminClient.getAnalysisAuthenticated("Bearer test", "", ANALYSIS_ID)).thenReturn(
                "{\"id\":\"" + ANALYSIS_ID + "\",\"projectId\":\"" + PROJECT_ID + "\",\"type\":\"PROJECT_UNDERSTANDING\","
                        + "\"status\":\"COMPLETED\",\"userGuidance\":{\"secret\":\"x\"},"
                        + "\"selectedSourceSnapshot\":{\"resolvedRevision\":\"rev-1\"}}");
        when(adminClient.getProjectFreshnessSummaryAuthenticated("Bearer test", "", PROJECT_ID))
                .thenReturn("{\"status\":\"CURRENT\",\"checkedSources\":[]}");

        JsonNode result = objectMapper.readTree(
                tool(authenticated()).getProjectBaselineStatus(SLUG, ANALYSIS_ID.toString(), null));

        assertThat(result.path("analysis").path("status").asText()).isEqualTo("COMPLETED");
        assertThat(result.path("analysis").path("sourceRevision").asText()).isEqualTo("rev-1");
        assertThat(result.path("analysis").has("userGuidance")).isFalse();
        assertThat(result.path("freshness").path("status").asText()).isEqualTo("CURRENT");
    }

    @Test
    void statusReadsTheAnalysisAndFreshnessWithTheDelegationOfTheRequest() {
        McpAuthenticatedPrincipalProvider delegated = () -> Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal("agent",
                        McpAuthenticatedPrincipalProvider.PrincipalKind.AI_AGENT, "test", "Bearer test", "grant"));
        when(adminClient.getAnalysisAuthenticated("Bearer test", "grant", ANALYSIS_ID)).thenReturn(
                "{\"id\":\"" + ANALYSIS_ID + "\",\"projectId\":\"" + PROJECT_ID + "\",\"status\":\"COMPLETED\"}");
        when(adminClient.getProjectFreshnessSummaryAuthenticated("Bearer test", "grant", PROJECT_ID))
                .thenReturn("{\"status\":\"CURRENT\"}");

        assertThat(tool(delegated).getProjectBaselineStatus(SLUG, ANALYSIS_ID.toString(), null))
                .contains("COMPLETED");
    }

    @Test
    void statusRejectsAnAnalysisOfAnotherProject() {
        when(adminClient.getAnalysisAuthenticated("Bearer test", "", ANALYSIS_ID)).thenReturn(
                "{\"id\":\"" + ANALYSIS_ID + "\",\"projectId\":\"" + UUID.randomUUID() + "\",\"status\":\"COMPLETED\"}");

        assertThatThrownBy(() -> tool(authenticated()).getProjectBaselineStatus(SLUG, ANALYSIS_ID.toString(), null))
                .isInstanceOf(McpError.class)
                .hasMessageContaining("not found for project");
        verify(adminClient, never()).getProjectFreshnessSummaryAuthenticated(any(), any(), any());
    }

    @Test
    void statusRejectsAMalformedAnalysisId() {
        assertThatThrownBy(() -> tool(authenticated()).getProjectBaselineStatus(SLUG, "not-a-uuid", null))
                .isInstanceOf(McpError.class)
                .hasMessageContaining("UUID");
    }

    @Test
    void unauthenticatedCallsAreRefused() {
        ProjectBaselineTool tool = tool(Optional::empty);

        assertThatThrownBy(() -> tool.refreshProjectBaseline(SLUG, null, null)).isInstanceOf(McpError.class);
        assertThatThrownBy(() -> tool.getProjectBaselineStatus(SLUG, ANALYSIS_ID.toString(), null))
                .isInstanceOf(McpError.class);
        verify(adminClient, never()).executeProjectUnderstandingAuthenticated(any(), any(), any());
    }

    @ParameterizedTest
    @ValueSource(ints = {502, 503, 504})
    void refreshAnsweredByAProxyLeavesTheOutcomeUnknown(int status) {
        // nginx answers 504 after 60 s while Core keeps preparing the analysis.
        assertRefreshUnknown(refreshFailure(answer(status, "<html>Gateway internal-host</html>")));
    }

    @Test
    void refreshTimeoutLeavesTheOutcomeUnknown() {
        assertRefreshUnknown(refreshFailure(
                new ResourceAccessException("internal-host", new HttpTimeoutException("timed out"))));
    }

    @ParameterizedTest
    @NullSource
    @ValueSource(strings = {"", " "})
    void emptyRefreshResultIsNotReportedAsSuccess(String body) {
        when(adminClient.executeProjectUnderstandingAuthenticated(any(), any(), any())).thenReturn(body);
        assertRefreshUnknown(refreshError());
    }

    @Test
    void refusedRefreshConnectionIsAnUnavailableBackend() {
        McpError error = refreshFailure(new ResourceAccessException("refused", new ConnectException("refused")));

        assertThat(data(error)).containsEntry("code", "TRANSIENT_INFRASTRUCTURE");
        assertThat(error.getJsonRpcError().message()).isEqualTo("DevLog backend is unavailable");
    }

    @ParameterizedTest
    @CsvSource({"400,FUNCTIONAL_ERROR", "401,CORE_AUTHENTICATION_FAILED", "403,CORE_AUTHORIZATION_FAILED",
            "404,CORE_RESOURCE_NOT_FOUND", "409,CORE_CONFLICT", "429,RATE_LIMITED", "500,CORE_INTERNAL_ERROR"})
    void refreshErrorsReportedByCoreAreConfirmed(int status, String code) {
        McpError error = refreshFailure(answer(status, "{\"status\":" + status + ",\"code\":\"CORE_CODE\"}"));

        assertThat(data(error)).containsEntry("code", code).containsEntry("retryable", false);
    }

    @Test
    void lostStatusReadIsStillAnUnavailableBackend() {
        when(adminClient.getAnalysisAuthenticated("Bearer test", "", ANALYSIS_ID)).thenThrow(answer(504, ""));

        McpError error = catchThrowableOfType(McpError.class,
                () -> tool(authenticated()).getProjectBaselineStatus(SLUG, ANALYSIS_ID.toString(), null));

        assertThat(data(error)).containsEntry("code", "TRANSIENT_INFRASTRUCTURE");
    }

    private void assertRefreshUnknown(McpError error) {
        assertThat(data(error)).containsEntry("code", "OPERATION_OUTCOME_UNKNOWN")
                .containsEntry("retryable", false).containsEntry("action", "RECONCILE_OPERATION_STATUS");
        assertThat(error.getJsonRpcError().message())
                .contains("outcome of the project baseline refresh is unknown", "Do not repeat it automatically",
                        "get_project_baseline_status")
                .doesNotContain("unavailable", "internal-host");
        verify(adminClient).executeProjectUnderstandingAuthenticated(any(), any(), any());
    }

    private McpError refreshFailure(RuntimeException failure) {
        when(adminClient.executeProjectUnderstandingAuthenticated(any(), any(), any())).thenThrow(failure);
        return refreshError();
    }

    private McpError refreshError() {
        return catchThrowableOfType(McpError.class,
                () -> tool(authenticated()).refreshProjectBaseline(SLUG, null, null));
    }

    private static RestClientResponseException answer(int status, String body) {
        return new RestClientResponseException("answer", status, "status", new HttpHeaders(),
                body.getBytes(StandardCharsets.UTF_8), StandardCharsets.UTF_8);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> data(McpError error) {
        return (Map<String, Object>) error.getJsonRpcError().data();
    }
}
