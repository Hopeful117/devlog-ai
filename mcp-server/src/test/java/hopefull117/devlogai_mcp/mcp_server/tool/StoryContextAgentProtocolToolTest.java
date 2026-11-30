package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResponse;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Supplier;

import io.modelcontextprotocol.spec.McpError;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.*;

class StoryContextAgentProtocolToolTest {
    @Test
    void reservesTaskBindingWithoutDispatchingProviderWork() throws Exception {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        UUID storyId = UUID.randomUUID();
        UUID taskId = UUID.randomUUID();
        when(client.reserveStoryContextAgentTaskBinding(
                eq("devlog-ai"), eq(storyId), eq("Bearer test"), eq("q1-prepare-1"), eq(""),
                eq(new DevlogProjectContextClient.SubmitRequest(
                        "engineering-story-context-analysis", List.of("story.md"), Map.of()))))
                .thenReturn(Map.of("aiTaskId", taskId, "provider", "chatgpt", "status", "CREATED"));
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), () -> Optional.of(
                        new McpAuthenticatedPrincipalProvider.McpPrincipal(
                                "agent-1", McpAuthenticatedPrincipalProvider.PrincipalKind.AI_AGENT,
                                "test", "Bearer test", "")), mock(ResourceSupport.class));

        String result = tool.prepareTaskBinding("devlog-ai", storyId, List.of("story.md"),
                "engineering-story-context-analysis", "q1-prepare-1", null);

        assertTrue(result.contains(taskId.toString()));
        verify(client).reserveStoryContextAgentTaskBinding(
                eq("devlog-ai"), eq(storyId), eq("Bearer test"), eq("q1-prepare-1"), eq(""),
                eq(new DevlogProjectContextClient.SubmitRequest(
                        "engineering-story-context-analysis", List.of("story.md"), Map.of())));
        verify(client, never()).submitStoryContextAgentTask(any(), any(), any(), any(), any(), any());
    }

    @Test
    void snapshotAdapterForwardsAuthenticatedPrincipalWithoutApplyingPolicy() {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        UUID snapshotId = UUID.randomUUID();
        when(client.getStoryContextAgentSnapshot(snapshotId, "human-1", "HUMAN", "test", "Bearer test", ""))
                .thenReturn(Map.of("id", snapshotId.toString()));
        McpAuthenticatedPrincipalProvider principalProvider = () -> Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal("human-1",
                        McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer test", ""));
        ResourceSupport resourceSupport = mock(ResourceSupport.class);
        when(resourceSupport.getAuthorizedSnapshot(any(), any())).thenAnswer(invocation ->
                ((Supplier<String>) invocation.getArgument(0)).get());
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), principalProvider,
                resourceSupport);

        String result = tool.getSnapshot(snapshotId);

        assertTrue(result.contains(snapshotId.toString()));
        verify(client).getStoryContextAgentSnapshot(snapshotId, "human-1", "HUMAN", "test", "Bearer test", "");
    }

    @Test
    void snapshotAdapterFailsWithMcpAuthenticationErrorWhenPrincipalIsAbsent() {
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                mock(DevlogProjectContextClient.class), new ObjectMapper(),
                () -> Optional.empty(), mock(ResourceSupport.class));

        assertThrows(McpError.class, () -> tool.getSnapshot(UUID.randomUUID()));
    }

    @Test
    void investigationTraceAdapterForwardsAuthenticatedPrincipalAndTaskId() {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        UUID taskId = UUID.randomUUID();
        Map<String, Object> trace = Map.of(
                "contractVersion", "core-investigation-trace/v1",
                "traceStatus", "COMPLETE");
        when(client.getStoryContextAgentInvestigationTraceAuthenticated(
                taskId, "Bearer test", "delegation-token")).thenReturn(trace);
        McpAuthenticatedPrincipalProvider principalProvider = () -> Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal(
                        "agent-1", McpAuthenticatedPrincipalProvider.PrincipalKind.AI_AGENT,
                        "test", "Bearer test", "delegation-token"));
        ResourceSupport resourceSupport = mock(ResourceSupport.class);
        when(resourceSupport.getAuthorizedSnapshot(any(), any())).thenAnswer(invocation ->
                ((Supplier<String>) invocation.getArgument(0)).get());
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), principalProvider, resourceSupport);

        String result = tool.getInvestigationTrace(taskId, null);

        assertTrue(result.contains("core-investigation-trace/v1"));
        assertTrue(result.contains("COMPLETE"));
        verify(client).getStoryContextAgentInvestigationTraceAuthenticated(
                taskId, "Bearer test", "delegation-token");
    }

    @Test
    void investigationTraceAdapterRejectsMissingPrincipalWithoutCallingCore() {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), () -> Optional.empty(), mock(ResourceSupport.class));

        assertThrows(McpError.class,
                () -> tool.getInvestigationTrace(UUID.randomUUID(), null));
        verifyNoInteractions(client);
    }

    @Test
    void resultAdapterReturnsCompleteCoreResponseAndForwardsAuthentication() throws Exception {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        UUID taskId = UUID.randomUUID();
        String completeMarker = "persisted-result-field-" + "x".repeat(12_000);
        Map<String, Object> freshness = new LinkedHashMap<>();
        freshness.put("state", "STALE");
        freshness.put("completeMarker", completeMarker);
        StoryContextAnalysisResponse response = new StoryContextAnalysisResponse(
                null, freshness, "STOP", Map.of("projectId", "project-1"),
                Map.of("source", "persisted-analysis"));
        when(client.getStoryContextAgentResultAuthenticated(
                taskId, "Bearer result-reader", "delegation-proof")).thenReturn(response);
        McpAuthenticatedPrincipalProvider principalProvider = () -> Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal(
                        "human-1", McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN,
                        "test", "Bearer result-reader", "delegation-proof"));
        ResourceSupport resourceSupport = mock(ResourceSupport.class);
        when(resourceSupport.getAuthorizedStoryContextResult(any(), any())).thenAnswer(invocation ->
                ((Supplier<String>) invocation.getArgument(0)).get());
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), principalProvider, resourceSupport);

        String result = tool.getResult(taskId, null);

        assertTrue(result.contains(completeMarker));
        assertTrue(result.contains("\"investigationStopReason\":\"STOP\""));
        assertTrue(result.contains("\"executionScope\""));
        assertTrue(result.contains("\"provenance\""));
        verify(client).getStoryContextAgentResultAuthenticated(
                taskId, "Bearer result-reader", "delegation-proof");
        verify(resourceSupport).getAuthorizedStoryContextResult(any(), eq(
                "Story Context result '%s' not found".formatted(taskId)));
        verify(client, never()).submitStoryContextAgentTask(any(), any(), any(), any(), any(), any());
        verify(client, never()).reserveStoryContextAgentTaskBinding(any(), any(), any(), any(), any(), any());
        verify(client, never()).submitStoryContextAgentFollowUp(
                any(), any(), any(), any(), any(), any(), any());
    }

    @Test
    void resultAdapterRejectsMissingPrincipalBeforeCallingCore() {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(), () -> Optional.empty(), mock(ResourceSupport.class));

        assertThrows(McpError.class, () -> tool.getResult(UUID.randomUUID(), null));
        verifyNoInteractions(client);
    }

    @Test
    void resultAdapterRejectsBlankBearerBeforeCallingCore() {
        DevlogProjectContextClient client = mock(DevlogProjectContextClient.class);
        StoryContextAgentProtocolTool tool = new StoryContextAgentProtocolTool(
                client, new ObjectMapper(),
                () -> Optional.of(new McpAuthenticatedPrincipalProvider.McpPrincipal(
                        "human-1", McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN,
                        "test", "  ", "delegation-proof")),
                mock(ResourceSupport.class));

        assertThrows(McpError.class, () -> tool.getResult(UUID.randomUUID(), null));
        verifyNoInteractions(client);
    }
}
