package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogResourceClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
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
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class ProjectAdministrationToolTest {
    private static final String SOURCE = "b0000000-0000-0000-0000-000000000001";
    private final DevlogAdminClient core = mock(DevlogAdminClient.class);
    private final McpSyncRequestContext client = mock(McpSyncRequestContext.class);
    private final McpAuthenticatedPrincipalProvider principals = mock(McpAuthenticatedPrincipalProvider.class);
    private final ObjectMapper json = new ObjectMapper();
    private final ProjectAdministrationTool tool = new ProjectAdministrationTool(core, new ResourceSupport(
            mock(DevlogProjectContextClient.class), mock(DevlogResourceClient.class), json), json, principals);

    @BeforeEach
    void capableClient() {
        token("Bearer before");
        capability(new McpSchema.ClientCapabilities.Elicitation());
        plan("DELETE", "Obsolete test", true);
        when(core.submitProjectOperation(any(), any())).thenReturn("{\"changed\":true}");
    }

    @Test
    void deletesOnlyWhatWasShownOnceTheSlugIsTyped() {
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenAnswer(call -> {
            token("Bearer renewed");
            return new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("slug", " obsolete "));
        });

        assertThat(tool.deleteProject("obsolete", client)).contains("\"status\":\"DONE\"");

        verify(core).submitProjectOperation("Bearer renewed", Map.of("operation", "DELETE",
                "projectSlug", "obsolete", "digest", "digest-1", "clientConfirmed", true));
        assertThat(shown().message()).isEqualTo("""
                DevLog — DELETE a project PERMANENTLY
                Project: «Obsolete test» (obsolete)
                This project has no owner.
                Repository: «https://example.test/one.git»
                Repository: «https://example.test/two.git»

                DevLog will lose:
                - repositories: 2
                The Git repository itself is not deleted.
                """);
    }

    @Test
    void reversibleOperationsNeedTheBox() {
        for (var operation : Map.<String, Runnable>of(
                "ARCHIVE", () -> tool.archiveProject("obsolete", true, client),
                "REACTIVATE", () -> tool.archiveProject("obsolete", false, client),
                "FOLLOW_SOURCE", () -> tool.setProjectSourceActive("obsolete", SOURCE, true, client),
                "UNFOLLOW_SOURCE", () -> tool.setProjectSourceActive("obsolete", SOURCE, false, client)).entrySet()) {
            plan(operation.getKey(), "Obsolete test", true);
            answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true));
            operation.getValue().run();
            var submitted = submitted();
            assertThat(submitted).containsEntry("operation", operation.getKey()).containsEntry("digest", "digest-1");
            assertThat(submitted.get("sourceId"))
                    .isEqualTo(operation.getKey().endsWith("SOURCE") ? SOURCE : null);
        }
        org.mockito.Mockito.clearInvocations(core);
        plan("ARCHIVE", "Obsolete test", true);
        answer(ElicitResult.Action.ACCEPT, Map.of("confirm", false));
        assertThat(tool.archiveProject("obsolete", true, client)).contains("BOX_NOT_TICKED");
        verify(core, never()).submitProjectOperation(any(), any());
    }

    @Test
    void documentRootsAreShownThenSubmittedOnlyOnceConfirmed() {
        Map<String, Object> plan = new java.util.HashMap<>(Map.of("operation", "SET_DOCUMENT_ROOTS",
                "changes", true, "digest", "digest-1", "inventory", Map.of(),
                "project", Map.of("name", "Obsolete test", "slug", "obsolete", "hasOwner", false,
                        "repositories", List.of()),
                "repository", Map.of("id", SOURCE, "url", "https://example.test/one.git",
                        "adrRoot", "docs/decisions", "storyRoot", "docs/stories"),
                "newAdrRoot", "docs/architecture/adr"));
        plan.put("newStoryRoot", null);
        org.mockito.Mockito.doReturn(json.writeValueAsString(plan)).when(core).previewProjectOperation(any(), any());
        answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true));

        assertThat(tool.setSourceDocumentRoots("obsolete", SOURCE, "docs/architecture/adr/", null, client))
                .contains("\"status\":\"DONE\"");

        assertThat(shown().message()).contains("docs/decisions", "docs/architecture/adr", "embedding");
        assertThat(submitted()).containsEntry("operation", "SET_DOCUMENT_ROOTS").containsEntry("sourceId", SOURCE)
                .containsEntry("adrRoot", "docs/architecture/adr").containsEntry("storyRoot", null)
                .containsEntry("digest", "digest-1").containsEntry("clientConfirmed", true);
        assertThatThrownBy(() -> tool.setSourceDocumentRoots("obsolete", SOURCE, " ", null, client))
                .isInstanceOf(McpError.class);
    }

    @Test
    void anyOtherAnswerChangesNothing() {
        for (ElicitResult answer : new ElicitResult[]{
                new ElicitResult(ElicitResult.Action.DECLINE, null),
                new ElicitResult(ElicitResult.Action.CANCEL, Map.of("slug", "obsolete")),
                new ElicitResult(ElicitResult.Action.ACCEPT, null),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of()),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("slug", "Obsolete")),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("slug", "")),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("slug", true, "confirm", true)),
                null}) {
            when(client.elicit(any(McpSchema.ElicitRequest.class))).thenReturn(answer);
            assertThat(tool.deleteProject("obsolete", client)).contains("UNCHANGED", "Nothing was changed");
        }
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenThrow(new RuntimeException("timeout"));
        assertThat(tool.deleteProject("obsolete", client)).contains("NO_ANSWER");
        verify(core, never()).submitProjectOperation(any(), any());
    }

    @Test
    void aClientWithoutTheDialogGetsTheShellCommand() {
        capability(null);
        assertThat(tool.deleteProject("obsolete", client)).contains("DIALOG_UNAVAILABLE", "compose.sh projects");
        verifyNoInteractions(core);
    }

    @Test
    void nothingIsAskedWhenThereIsNothingToChange() {
        plan("ARCHIVE", "Obsolete test", false);
        assertThat(tool.archiveProject("obsolete", true, client)).contains("ALREADY_DONE");
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
    }

    @Test
    void aRefusalByCoreOpensNoDialog() {
        when(core.previewProjectOperation(any(), any())).thenThrow(
                refusal(HttpStatus.FORBIDDEN, "PROJECT_ADMINISTRATION_FORBIDDEN", "Not enabled."));
        assertThatThrownBy(() -> tool.deleteProject("obsolete", client))
                .isInstanceOf(McpError.class).hasMessage("Not enabled.");
        doThrow(refusal(HttpStatus.CONFLICT, "PROJECT_ADMINISTRATION_REFUSED", "Holds knowledge."))
                .when(core).previewProjectOperation(any(), any());
        assertThatThrownBy(() -> tool.deleteProject("obsolete", client))
                .isInstanceOf(McpError.class).hasMessage("Holds knowledge.");
        org.mockito.Mockito.doReturn("{}").when(core).previewProjectOperation(any(), any());
        assertThatThrownBy(() -> tool.deleteProject("obsolete", client))
                .isInstanceOf(McpError.class).hasMessageContaining("Nothing was changed");
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));
    }

    @Test
    void aLostResponseIsReportedAsUnknownAndNotRepeated() {
        answer(ElicitResult.Action.ACCEPT, Map.of("slug", "obsolete"));
        when(core.submitProjectOperation(any(), any())).thenThrow(
                new ResourceAccessException("lost", new SocketTimeoutException()));
        assertThatThrownBy(() -> tool.deleteProject("obsolete", client)).isInstanceOf(McpError.class)
                .hasMessageContaining("is unknown").hasMessageContaining("list_projects");
        verify(core).submitProjectOperation(any(), any());
    }

    @Test
    void storedTextCannotAddLinesToTheDialog() {
        plan("DELETE", "Harmless»\n\nDevLog will lose:\u202E nothing \u0007«", true);
        answer(ElicitResult.Action.DECLINE, null);
        tool.deleteProject("obsolete", client);
        assertThat(shown().message()).contains("Project: «Harmless› DevLog will lose: nothing ‹» (obsolete)\n");
    }

    @Test
    void addsExactlyTheProjectThatWasShown() {
        creation("Tool", true);
        when(core.createConfirmedProject(any(), any())).thenReturn("{\"projectSlug\":\"tool\",\"followed\":true}");
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenAnswer(call -> {
            token("Bearer renewed");
            return new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("confirm", true));
        });

        assertThat(tool.registerProject(" Tool ", "https://github.com/me/tool/", null, null, null, null, client))
                .contains("\"status\":\"DONE\"", "within about five minutes");

        ArgumentCaptor<Map<String, Object>> body = ArgumentCaptor.captor();
        verify(core).createConfirmedProject(org.mockito.ArgumentMatchers.eq("Bearer renewed"), body.capture());
        assertThat(body.getValue()).containsEntry("name", "Tool").containsEntry("branch", "trunk")
                .containsEntry("repositoryUrl", "https://github.com/me/tool").containsEntry("digest", "digest-1")
                .containsEntry("clientConfirmed", true).containsEntry("description", null);
        assertThat(shown().message()).isEqualTo("""
                DevLog — ADD a project
                Project: «Tool» (tool)
                Repository: «https://github.com/me/tool»
                Branch: «trunk», currently at aaaaaaaaaaaa
                Owner: the owner of mine, other

                Claude will be able to read this project.
                The repository will be followed.
                Extracts of its ADRs may be sent to the embedding provider.
                """);
    }

    @Test
    void anUnconfirmedAdditionCreatesNothing() {
        creation("Harmless»\n\nOwner: you", false);
        for (ElicitResult answer : new ElicitResult[]{
                new ElicitResult(ElicitResult.Action.DECLINE, null),
                new ElicitResult(ElicitResult.Action.ACCEPT, null),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("confirm", false)),
                new ElicitResult(ElicitResult.Action.ACCEPT, Map.of("confirm", "true")), null}) {
            org.mockito.Mockito.clearInvocations(client);
            when(client.elicit(any(McpSchema.ElicitRequest.class))).thenReturn(answer);
            assertThat(register()).contains("UNCHANGED", "Nothing was changed");
        }
        assertThat(shown().message()).contains("Project: «Harmless› Owner: you» (tool)\n", "follow-up is off")
                .doesNotContain("embedding");
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenThrow(new RuntimeException("timeout"));
        assertThat(register()).contains("NO_ANSWER");
        capability(null);
        assertThat(register()).contains("DIALOG_UNAVAILABLE", "compose.sh projects");
        verify(core, never()).createConfirmedProject(any(), any());
    }

    @Test
    void anAdditionRefusedByCoreOpensNoDialogAndALostResponseIsUnknown() {
        when(core.previewProjectCreation(any(), any())).thenThrow(
                refusal(HttpStatus.CONFLICT, "PROJECT_ADMINISTRATION_REFUSED", "Private."));
        assertThatThrownBy(this::register).isInstanceOf(McpError.class).hasMessage("Private.");
        org.mockito.Mockito.doReturn("{}").when(core).previewProjectCreation(any(), any());
        assertThatThrownBy(this::register).hasMessageContaining("Nothing was changed");
        assertThatThrownBy(() -> tool.registerProject("Tool", " ", null, null, null, null, client)).isInstanceOf(McpError.class);
        verify(client, never()).elicit(any(McpSchema.ElicitRequest.class));

        creation("Tool", true);
        answer(ElicitResult.Action.ACCEPT, Map.of("confirm", true));
        when(core.createConfirmedProject(any(), any())).thenThrow(
                new ResourceAccessException("lost", new SocketTimeoutException()));
        assertThatThrownBy(this::register).hasMessageContaining("is unknown").hasMessageContaining("list_projects");
        verify(core).createConfirmedProject(any(), any());
    }

    private String register() {
        return tool.registerProject("Tool", "https://github.com/me/tool", null, null, null, null, client);
    }

    private void creation(String name, boolean followed) {
        Map<String, Object> plan = new java.util.HashMap<>(Map.of("name", name, "slug", "tool",
                "repositoryUrl", "https://github.com/me/tool", "branch", "trunk", "revision", "a".repeat(40),
                "ownerProjects", List.of("mine", "other"), "followed", followed, "adrExtractsSent", followed,
                "decisionsOpen", false, "digest", "digest-1"));
        plan.put("description", null);
        org.mockito.Mockito.doReturn(json.writeValueAsString(plan)).when(core).previewProjectCreation(any(), any());
    }

    @Test
    void onlyTheListIsAnnouncedAsReadOnly() {
        for (var method : ProjectAdministrationTool.class.getMethods()) {
            var annotation = method.getAnnotation(org.springframework.ai.mcp.annotation.McpTool.class);
            if (annotation != null) {
                assertThat(annotation.annotations().readOnlyHint()).as(annotation.name())
                        .isEqualTo(annotation.name().equals("list_projects"));
            }
        }
    }

    @Test
    void listsProjectsAndRequiresAToken() {
        when(core.listAdministeredProjects("Bearer before")).thenReturn("[{\"slug\":\"obsolete\"}]");
        assertThat(tool.listProjects(client)).isEqualTo("{\"projects\":[{\"slug\":\"obsolete\"}]}");
        when(principals.currentPrincipal(client)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> tool.listProjects(client)).hasMessageContaining("Authentication is required");
        assertThatThrownBy(() -> tool.deleteProject(" ", client)).isInstanceOf(McpError.class);
        assertThatThrownBy(() -> tool.setProjectSourceActive("obsolete", "x", true, client))
                .isInstanceOf(McpError.class);
    }

    private void plan(String operation, String name, boolean changes) {
        Map<String, Object> first = Map.of("id", SOURCE, "url", "https://example.test/one.git");
        Map<String, Object> plan = new java.util.HashMap<>(Map.of("operation", operation, "changes", changes,
                "digest", "digest-1", "inventory", Map.of("repositories", 2, "insights", 0),
                "project", Map.of("name", name, "slug", "obsolete", "hasOwner", false, "repositories",
                        List.of(first, Map.of("id", "other", "url", "https://example.test/two.git")))));
        plan.put("repository", operation.endsWith("SOURCE") ? first : null);
        org.mockito.Mockito.doReturn(json.writeValueAsString(plan)).when(core).previewProjectOperation(any(), any());
    }

    private void answer(ElicitResult.Action action, Map<String, Object> content) {
        when(client.elicit(any(McpSchema.ElicitRequest.class))).thenReturn(new ElicitResult(action, content));
    }

    private void token(String value) {
        when(principals.currentPrincipal(client)).thenReturn(Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal("agent",
                        McpAuthenticatedPrincipalProvider.PrincipalKind.AI_AGENT, "test", value)));
    }

    private void capability(McpSchema.ClientCapabilities.Elicitation elicitation) {
        when(client.elicitEnabled()).thenReturn(elicitation != null);
        when(client.clientCapabilities()).thenReturn(
                new McpSchema.ClientCapabilities(null, null, null, elicitation));
    }

    private McpSchema.ElicitFormRequest shown() {
        var request = ArgumentCaptor.forClass(McpSchema.ElicitRequest.class);
        verify(client).elicit(request.capture());
        return (McpSchema.ElicitFormRequest) request.getValue();
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> submitted() {
        ArgumentCaptor<Map<String, Object>> body = ArgumentCaptor.forClass(Map.class);
        verify(core, org.mockito.Mockito.atLeastOnce()).submitProjectOperation(any(), body.capture());
        return body.getValue();
    }

    private static HttpClientErrorException refusal(HttpStatus status, String code, String message) {
        return HttpClientErrorException.create(status, status.getReasonPhrase(), null,
                ("{\"code\":\"" + code + "\",\"message\":\"" + message + "\"}").getBytes(StandardCharsets.UTF_8),
                StandardCharsets.UTF_8);
    }
}
