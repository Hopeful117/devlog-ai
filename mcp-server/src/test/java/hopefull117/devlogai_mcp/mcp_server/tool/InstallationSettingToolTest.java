package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpSchema;
import io.modelcontextprotocol.spec.McpSchema.ElicitResult;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import tools.jackson.databind.ObjectMapper;

import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class InstallationSettingToolTest {
    private final DevlogAdminClient core = mock(DevlogAdminClient.class);
    private final McpSyncRequestContext client = mock(McpSyncRequestContext.class);
    private final McpAuthenticatedPrincipalProvider principals = mock(McpAuthenticatedPrincipalProvider.class);
    private final InstallationSettingTool tool =
            new InstallationSettingTool(core, new ObjectMapper(), principals);

    @BeforeEach
    void capableClient() {
        var principal = mock(McpAuthenticatedPrincipalProvider.McpPrincipal.class);
        when(principal.bearerToken()).thenReturn("Bearer token");
        when(principals.currentPrincipal(client)).thenReturn(Optional.of(principal));
        when(client.elicitEnabled()).thenReturn(true);
        when(client.clientCapabilities()).thenReturn(McpSchema.ClientCapabilities.builder()
                .elicitation().build());
        current("{\"value\":2500,\"clientChange\":true}");
        when(core.changeConfirmedOutputAllowance(any(), any())).thenReturn("{\"value\":6000}");
    }

    @Test
    void sendsOnlyWhatTheUserConfirmed() {
        answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true));

        assertThat(tool.setAllowance(6000, client)).contains("\"status\":\"DONE\"");

        verify(core).changeConfirmedOutputAllowance("Bearer token", Map.of("value", 6000, "expectedValue", 2500));
        var shown = ArgumentCaptor.forClass(McpSchema.ElicitRequest.class);
        verify(client).elicit(shown.capture());
        assertThat(shown.getValue().message()).contains("Current: 2500 tokens", "New: 6000 tokens");
    }

    @Test
    void changesNothingWithoutAnExplicitConfirmation() {
        answer(ElicitResult.Action.DECLINE, Map.of());
        assertThat(tool.setAllowance(6000, client)).contains("REFUSED");
        answer(ElicitResult.Action.ACCEPT, Map.of("confirm", false));
        assertThat(tool.setAllowance(6000, client)).contains("BOX_NOT_TICKED");
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenThrow(new IllegalStateException("timeout"));
        assertThat(tool.setAllowance(6000, client)).contains("NO_ANSWER");
        when(client.elicitEnabled()).thenReturn(false);
        assertThat(tool.setAllowance(6000, client)).contains("DIALOG_UNAVAILABLE");

        verify(core, never()).changeConfirmedOutputAllowance(any(), any());
    }

    @Test
    void asksNothingWhenTheInstallationRefusesClientChanges() {
        current("{\"value\":2500,\"clientChange\":false}");

        assertThat(tool.setAllowance(6000, client)).contains("NOT_ALLOWED");

        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
        verify(core, never()).changeConfirmedOutputAllowance(any(), any());
    }

    private void current(String view) {
        when(core.getOutputAllowance(any())).thenReturn(view);
    }

    private void answer(ElicitResult.Action action, Map<String, Object> content) {
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenReturn(new ElicitResult(action, content));
    }
}
