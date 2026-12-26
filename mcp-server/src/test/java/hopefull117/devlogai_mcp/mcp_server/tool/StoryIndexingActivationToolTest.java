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
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.HttpClientErrorException;
import tools.jackson.databind.ObjectMapper;

import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

/** Story 0313 AC-13: Story indexing has its own tools and never goes through the ADR endpoints. */
class StoryIndexingActivationToolTest {

    private static final String SLUG = "devlog-ai";
    private static final UUID PROJECT_ID = UUID.fromString("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee");
    private static final UUID SOURCE_ID = UUID.fromString("11111111-2222-3333-4444-555555555555");
    private static final String TOKEN = "Bearer caller-token";

    private final DevlogProjectContextClient projects = mock(DevlogProjectContextClient.class);
    private final DevlogResourceClient resources = mock(DevlogResourceClient.class);
    private final DevlogAdminClient admin = mock(DevlogAdminClient.class);
    private final ResourceSupport support = new ResourceSupport(projects, resources, new ObjectMapper());
    private final StoryIndexingActivationTool tool = new StoryIndexingActivationTool(admin, support,
            () -> Optional.of(new McpAuthenticatedPrincipalProvider.McpPrincipal(
                    "owner", McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", TOKEN, "")));

    @BeforeEach
    void setUp() {
        when(projects.getProjectContext(SLUG)).thenReturn(
                new ProjectContext(PROJECT_ID, SLUG, "DevLog AI", "", "ACTIVE", List.of()));
        when(resources.listProjectSources(PROJECT_ID)).thenReturn("[{\"id\":\"" + SOURCE_ID + "\",\"active\":true}]");
    }

    @Test
    void eachToolForwardsTheCallerTokenToItsStoryEndpoint() {
        when(admin.storyIndexingReadinessAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID)).thenReturn("readiness");
        when(admin.startStoryIndexingAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID)).thenReturn("start");
        when(admin.storyIndexingStatusAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID)).thenReturn("status");

        assertThat(tool.getStoryIndexingReadiness(SLUG, null, null)).isEqualTo("readiness");
        assertThat(tool.startStoryIndexing(SLUG, SOURCE_ID.toString(), null)).isEqualTo("start");
        assertThat(tool.getStoryIndexingStatus(SLUG, " ", null)).isEqualTo("status");
        verify(admin).storyIndexingReadinessAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID);
        verify(admin).startStoryIndexingAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID);
        verify(admin).storyIndexingStatusAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID);
        verifyNoMoreInteractions(admin);
    }

    @Test
    void missingTokenOrInvalidSourceNeverReachesTheBackend() {
        var anonymous = new StoryIndexingActivationTool(admin, support, Optional::empty);
        assertThatThrownBy(() -> anonymous.startStoryIndexing(SLUG, null, null)).isInstanceOf(McpError.class);
        assertThatThrownBy(() -> tool.startStoryIndexing(SLUG, "not-a-uuid", null)).isInstanceOf(McpError.class);
        verifyNoInteractions(admin);
    }

    @Test
    void aRefusedStartIsAnMcpError() {
        when(admin.startStoryIndexingAuthenticated(TOKEN, PROJECT_ID, SOURCE_ID)).thenThrow(
                HttpClientErrorException.create(HttpStatus.CONFLICT, "Conflict", null,
                        "{\"message\":\"Targeted Story indexing is disabled\"}".getBytes(StandardCharsets.UTF_8),
                        StandardCharsets.UTF_8));

        assertThatThrownBy(() -> tool.startStoryIndexing(SLUG, null, null)).isInstanceOf(McpError.class);
    }

    @Test
    void onlyTheStartAsksForApprovalAndSaysWhatIsSent() {
        Map<String, String> descriptions = new HashMap<>();
        for (Method method : StoryIndexingActivationTool.class.getDeclaredMethods()) {
            McpTool annotation = method.getAnnotation(McpTool.class);
            if (annotation != null) descriptions.put(annotation.name(), annotation.description());
        }

        assertThat(descriptions).containsOnlyKeys(
                "get_story_indexing_readiness", "start_story_indexing", "get_story_indexing_status");
        assertThat(descriptions.get("start_story_indexing")).contains(
                "sends the text of the repository's Story documents to the configured embedding provider",
                "authorization given for ADRs does not cover Stories",
                "Requires human approval (tool-call confirmation)");
        assertThat(List.of("get_story_indexing_readiness", "get_story_indexing_status"))
                .allSatisfy(name -> assertThat(descriptions.get(name))
                        .contains("Never calls an embedding provider").doesNotContain("Requires human approval"));
    }
}
