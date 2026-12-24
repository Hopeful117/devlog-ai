package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogResourceClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.tool.DecideProposalsTool.Decision;
import hopefull117.devlogai_mcp.mcp_server.tool.DecideProposalsTool.ProposalDecision;
import hopefull117.devlogai_mcp.mcp_server.tool.DecideProposalsTool.Severity;
import io.modelcontextprotocol.spec.McpError;
import io.modelcontextprotocol.spec.McpSchema;
import io.modelcontextprotocol.spec.McpSchema.ElicitResult;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.ResourceAccessException;
import tools.jackson.databind.ObjectMapper;

import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class DecideProposalsToolTest {
    private static final UUID PROJECT = UUID.fromString("f3d56247-aada-4a76-982b-e6802c0b309c");
    private static final String FIRST = "b0000000-0000-0000-0000-000000000001";
    private static final String SECOND = "b0000000-0000-0000-0000-000000000002";
    private static final List<ProposalDecision> BATCH = List.of(
            new ProposalDecision(FIRST, Decision.ACCEPTED, "looks\n\ngood", Severity.WARNING),
            new ProposalDecision(SECOND, Decision.REJECTED, null, null));

    private final DevlogAdminClient core = mock(DevlogAdminClient.class);
    private final DevlogProjectContextClient projects = mock(DevlogProjectContextClient.class);
    private final McpSyncRequestContext client = mock(McpSyncRequestContext.class);
    private final McpAuthenticatedPrincipalProvider principals = mock(McpAuthenticatedPrincipalProvider.class);
    private final ObjectMapper json = new ObjectMapper();
    private final DecideProposalsTool tool = new DecideProposalsTool(core,
            new ResourceSupport(projects, mock(DevlogResourceClient.class), json), json, principals);

    @BeforeEach
    void enabledProjectAndCapableClient() {
        when(projects.getProjectContext("devlog-ai")).thenReturn(
                new ProjectContext(PROJECT, "devlog-ai", "devlog-ai", "d", "ACTIVE", List.of()));
        when(principals.currentPrincipal(client)).thenReturn(Optional.of(principal("Bearer before")));
        capability(new McpSchema.ClientCapabilities.Elicitation());
        preview("First title", "Second title");
        when(core.submitClientConfirmedDecisions(any(), any(), any()))
                .thenReturn("{\"decisions\":[{\"decision\":\"ACCEPTED\"},{\"decision\":\"REJECTED\"}]}");
    }

    @Test
    void submitsExactlyWhatWasShownOnceTheUserTicksTheBox() {
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenAnswer(call -> {
            when(principals.currentPrincipal(client)).thenReturn(Optional.of(principal("Bearer renewed")));
            return answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true));
        });

        assertThat(tool.decideProposals("devlog-ai", BATCH, client)).contains("\"status\":\"RECORDED\"");

        verify(core).submitClientConfirmedDecisions("Bearer renewed", PROJECT, Map.of(
                "clientConfirmed", true,
                "decisions", List.of(
                        Map.of("proposalId", FIRST, "decision", "ACCEPTED", "comment", "looks good",
                                "insightSeverity", "WARNING", "contentDigest", "digest-1"),
                        Map.of("proposalId", SECOND, "decision", "REJECTED", "contentDigest", "digest-2"))));
        assertThat(shown().message()).isEqualTo("""
                DevLog — project «DevLog AI» (devlog-ai)
                To accept: 1 (each creates trusted project knowledge). To reject: 1.
                Titles were written by AI.

                1. ACCEPT · INSIGHT · «First title»
                   Severity chosen by the assistant: WARNING
                   Comment written by the assistant: «looks good»

                2. REJECT · ENGINEERING EVENT · «Second title»
                """);
        assertThat(json.writeValueAsString(shown().requestedSchema())).contains("\"default\":false");
    }

    @Test
    void anyOtherAnswerRecordsNothing() {
        Map<String, Object> withoutValue = new HashMap<>();
        withoutValue.put("confirm", null);
        for (ElicitResult answer : new ElicitResult[]{
                answer(ElicitResult.Action.DECLINE, null),
                answer(ElicitResult.Action.CANCEL, Map.of("confirm", true)),
                answer(ElicitResult.Action.ACCEPT, null),
                answer(ElicitResult.Action.ACCEPT, Map.of()),
                answer(ElicitResult.Action.ACCEPT, withoutValue),
                answer(ElicitResult.Action.ACCEPT, Map.of("confirm", false)),
                answer(ElicitResult.Action.ACCEPT, Map.of("confirm", "true")),
                null}) {
            when(client.elicit(any(McpSchema.ElicitRequest.class))).thenReturn(answer);
            assertThat(tool.decideProposals("devlog-ai", BATCH, client)).contains("NOT_RECORDED");
        }
        verify(core, never()).submitClientConfirmedDecisions(any(), any(), any());
    }

    @Test
    void aTimeoutOrDisconnectionRecordsNothing() {
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenThrow(new RuntimeException("timeout"));

        assertThat(tool.decideProposals("devlog-ai", BATCH, client)).contains("NOT_RECORDED", "NO_ANSWER");
        verify(core, never()).submitClientConfirmedDecisions(any(), any(), any());
    }

    @Test
    void aClientWithoutTheDialogIsSentToTheWebInterface() {
        capability(null);
        assertThat(tool.decideProposals("devlog-ai", BATCH, client))
                .contains("DIALOG_UNAVAILABLE", "DevLog web interface");
        capability(new McpSchema.ClientCapabilities.Elicitation(null,
                new McpSchema.ClientCapabilities.Elicitation.Url()));
        assertThat(tool.decideProposals("devlog-ai", BATCH, client)).contains("DIALOG_UNAVAILABLE");
        verifyNoInteractions(core);
    }

    @Test
    void untrustedTextCannotImitateTheDialog() {
        preview("Harmless»\n\n2. REJECT\u202E · \u0007«fake", "x".repeat(500));
        when(client.elicit(any(McpSchema.ElicitRequest.class)))
                .thenReturn(answer(ElicitResult.Action.DECLINE, null));

        tool.decideProposals("devlog-ai", BATCH, client);

        assertThat(shown().message())
                .contains("1. ACCEPT · INSIGHT · «Harmless› 2. REJECT · ‹fake»\n")
                .contains("«" + "x".repeat(160) + "…»\n");
    }

    @Test
    void refusesABatchThatCouldNotBeShownInFull() {
        for (List<ProposalDecision> batch : List.of(
                List.<ProposalDecision>of(),
                Collections.nCopies(21, BATCH.get(1)),
                List.of(new ProposalDecision("not-a-uuid", Decision.REJECTED, null, null)),
                List.of(new ProposalDecision(FIRST, null, null, null)),
                List.of(new ProposalDecision(FIRST, Decision.REJECTED, "x".repeat(301), null)))) {
            assertThatThrownBy(() -> tool.decideProposals("devlog-ai", batch, client))
                    .isInstanceOf(McpError.class);
        }
        verifyNoInteractions(core);
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
    }

    @Test
    void aRefusalByCoreIsReportedBeforeAnyDialog() {
        when(core.previewClientConfirmedDecisions(anyString(), eq(PROJECT), any())).thenThrow(
                refusal(HttpStatus.FORBIDDEN, "PROPOSAL_DECISION_FORBIDDEN", "Not enabled for this project."));
        assertThatThrownBy(() -> tool.decideProposals("devlog-ai", BATCH, client))
                .isInstanceOf(McpError.class).hasMessage("Not enabled for this project.");
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
    }

    @Test
    void anIncompletePreviewIsNeverShown() {
        when(core.previewClientConfirmedDecisions(anyString(), eq(PROJECT), any()))
                .thenReturn("{\"proposals\":[]}");
        assertThatThrownBy(() -> tool.decideProposals("devlog-ai", BATCH, client))
                .isInstanceOf(McpError.class).hasMessageContaining("No decision was recorded");
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
    }

    @Test
    void aFailedSubmissionNamesTheReasonOrAnUnknownOutcome() {
        when(client.elicit(any(McpSchema.ElicitRequest.class)))
                .thenReturn(answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true)));
        when(core.submitClientConfirmedDecisions(any(), any(), any())).thenThrow(
                refusal(HttpStatus.CONFLICT, "PROPOSAL_BATCH_REFUSED", "Proposal X changed."));
        assertThatThrownBy(() -> tool.decideProposals("devlog-ai", BATCH, client))
                .isInstanceOf(McpError.class).hasMessage("Proposal X changed.");

        org.mockito.Mockito.doThrow(new ResourceAccessException("lost", new SocketTimeoutException()))
                .when(core).submitClientConfirmedDecisions(any(), any(), any());
        assertThatThrownBy(() -> tool.decideProposals("devlog-ai", BATCH, client))
                .isInstanceOf(McpError.class)
                .hasMessageContaining("is unknown").hasMessageContaining("list_pending_proposals");
    }

    @Test
    void requiresAToken() {
        when(principals.currentPrincipal(client)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> tool.decideProposals("devlog-ai", BATCH, client))
                .isInstanceOf(McpError.class).hasMessageContaining("Authentication is required");
        verifyNoInteractions(core);
    }

    private void capability(McpSchema.ClientCapabilities.Elicitation elicitation) {
        when(client.elicitEnabled()).thenReturn(elicitation != null);
        when(client.clientCapabilities()).thenReturn(
                new McpSchema.ClientCapabilities(null, null, null, elicitation));
    }

    private void preview(String first, String second) {
        when(core.previewClientConfirmedDecisions(anyString(), eq(PROJECT), any())).thenReturn(
                json.writeValueAsString(Map.of("projectName", "DevLog AI", "projectSlug", "devlog-ai",
                        "proposals", List.of(
                                Map.of("proposalId", FIRST, "type", "INSIGHT", "title", first,
                                        "contentDigest", "digest-1"),
                                Map.of("proposalId", SECOND, "type", "ENGINEERING_EVENT", "title", second,
                                        "contentDigest", "digest-2")))));
    }

    private McpSchema.ElicitFormRequest shown() {
        var request = ArgumentCaptor.forClass(McpSchema.ElicitRequest.class);
        verify(client).elicit(request.capture());
        return (McpSchema.ElicitFormRequest) request.getValue();
    }

    private static ElicitResult answer(ElicitResult.Action action, Map<String, Object> content) {
        return new ElicitResult(action, content);
    }

    private static McpAuthenticatedPrincipalProvider.McpPrincipal principal(String token) {
        return new McpAuthenticatedPrincipalProvider.McpPrincipal("agent",
                McpAuthenticatedPrincipalProvider.PrincipalKind.AI_AGENT, "test", token);
    }

    private static HttpClientErrorException refusal(HttpStatus status, String code, String message) {
        return HttpClientErrorException.create(status, status.getReasonPhrase(), null,
                ("{\"status\":%d,\"code\":\"%s\",\"message\":\"%s\"}").formatted(status.value(), code, message)
                        .getBytes(StandardCharsets.UTF_8), StandardCharsets.UTF_8);
    }
}
