package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;

class ClientProjectAdministrationServiceTest {
    private static final AuthenticatedPrincipal AGENT =
            new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer");
    private static final List<AuthenticatedPrincipal> OTHERS = List.of(
            new AuthenticatedPrincipal("other", PrincipalKind.AI_AGENT, "issuer"),
            new AuthenticatedPrincipal("agent", PrincipalKind.HUMAN, "issuer"),
            new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer", null, "grant", null, null),
            new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer", "actor", "grant", "p", "s"));

    private final ProjectAdministrationService administration = mock(ProjectAdministrationService.class);
    private final ProjectCreationService creation = mock(ProjectCreationService.class);

    @Test
    void withTheSettingOffNothingButTheAgentsOwnProjectsCanBeRead() {
        ClientProjectAdministrationService service = service(false);
        for (ProjectOperation operation : ProjectOperation.values()) {
            assertThatThrownBy(() -> service.preview(request(operation, true), AGENT))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
            assertThatThrownBy(() -> service.submit(request(operation, true), AGENT))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
        }
        assertThatThrownBy(() -> service.previewCreation(creation(true), AGENT))
                .isInstanceOf(ProjectAdministrationForbiddenException.class);
        assertThatThrownBy(() -> service.create(creation(true), AGENT))
                .isInstanceOf(ProjectAdministrationForbiddenException.class);
        verifyNoInteractions(administration, creation);
        service.list(AGENT);
        verify(administration).list(Set.of("devlog-ai"));
    }

    @Test
    void theSettingOpensThePathToTheConfiguredAgentOnly() {
        ClientProjectAdministrationService service = service(true);
        for (AuthenticatedPrincipal other : OTHERS) {
            assertThatThrownBy(() -> service.list(other)).isInstanceOf(ProjectAdministrationForbiddenException.class);
            assertThatThrownBy(() -> service.submit(request(ProjectOperation.ARCHIVE, true), other))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
            assertThatThrownBy(() -> service.previewCreation(creation(false), other))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
            assertThatThrownBy(() -> service.create(creation(true), other))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
        }
        verifyNoInteractions(administration, creation);
        when(administration.list(null)).thenReturn(List.of(overview("devlog-ai"), overview("closed")));
        assertThat(service.list(AGENT)).extracting(ProjectOverview::slug, ProjectOverview::agentAccess)
                .containsExactly(tuple("devlog-ai", true), tuple("closed", false));
        service.create(creation(true), AGENT);
        verify(creation).apply(new ProjectCreation("New", null, "https://github.com/me/new", "main"), false, "digest",
                AdministrationChannel.CLIENT_CONFIRMED, "agent");
        service.submit(request(ProjectOperation.ARCHIVE, true), AGENT);
        verify(administration).apply(ProjectOperation.ARCHIVE, "test", null, "digest", false,
                AdministrationChannel.CLIENT_CONFIRMED, "agent");
    }

    @Test
    void refusesBeforeTheDialogWhatClaudeMayNotDelete() {
        when(administration.plan(ProjectOperation.DELETE, "test", null)).thenReturn(new ProjectOperationPlan(
                ProjectOperation.DELETE, new ProjectOverview(UUID.randomUUID(), "test", "Test", "ACTIVE", false, 1, false,
                List.of()), null, Map.of(), true, "digest"));

        assertThatThrownBy(() -> service(true).preview(request(ProjectOperation.DELETE, false), AGENT))
                .hasMessageContaining("accepted knowledge").hasMessageContaining("compose.sh projects delete");
    }

    @Test
    void anUnconfirmedOperationIsNotApplied() {
        assertThatThrownBy(() -> service(true).submit(request(ProjectOperation.ARCHIVE, false), AGENT))
                .isInstanceOf(ProjectAdministrationRefusedException.class);
        verify(administration, never()).apply(any(), any(), any(), any(), anyBoolean(), any(), any());
        assertThatThrownBy(() -> service(true).create(creation(false), AGENT))
                .isInstanceOf(ProjectAdministrationRefusedException.class);
        verifyNoInteractions(creation);
    }

    @Test
    void settingDocumentRootsNeedsTheSettingAndAConfirmation() {
        var source = java.util.UUID.randomUUID();
        var unconfirmed = new ClientProjectOperationRequest(ProjectOperation.SET_DOCUMENT_ROOTS, "test", source,
                "digest", false, "docs/architecture/adr", null);
        var confirmed = new ClientProjectOperationRequest(ProjectOperation.SET_DOCUMENT_ROOTS, "test", source,
                "digest", true, "docs/architecture/adr", null);
        var roots = new com.hopeful117.devlogai.repositorycontext.DocumentRoots("docs/architecture/adr", null);

        assertThatThrownBy(() -> service(false).submit(confirmed, AGENT)).isInstanceOf(RuntimeException.class);
        assertThatThrownBy(() -> service(true).submit(unconfirmed, AGENT))
                .isInstanceOf(ProjectAdministrationRefusedException.class);
        verifyNoInteractions(administration);

        service(true).preview(unconfirmed, AGENT);
        service(true).submit(confirmed, AGENT);

        verify(administration).planRoots("test", source, roots);
        verify(administration).applyRoots("test", source, roots, "digest",
                AdministrationChannel.CLIENT_CONFIRMED, AGENT.principalId());
    }

    @Test
    void theAgentCannotChangeItsOwnAccess() {
        for (ProjectOperation operation : List.of(ProjectOperation.OPEN_TO_AGENT, ProjectOperation.CLOSE_TO_AGENT)) {
            assertThatThrownBy(() -> service(true).preview(request(operation, false), AGENT))
                    .hasMessageContaining("only by the operator");
            assertThatThrownBy(() -> service(true).submit(request(operation, true), AGENT))
                    .hasMessageContaining("only by the operator");
        }
        verifyNoInteractions(administration);
    }

    private static ClientProjectCreationRequest creation(boolean confirmed) {
        return new ClientProjectCreationRequest("New", null, "https://github.com/me/new", "main", "digest", confirmed);
    }

    private ClientProjectAdministrationService service(boolean enabled) {
        return new ClientProjectAdministrationService(administration, creation, new CoreProjectAuthorizationService(
                mock(ProjectRepository.class), mock(ProjectMembershipRepository.class), "agent", "devlog-ai", "",
                enabled));
    }

    private static ClientProjectOperationRequest request(ProjectOperation operation, boolean confirmed) {
        return new ClientProjectOperationRequest(operation, "test", null, "digest", confirmed);
    }

    private static ProjectOverview overview(String slug) {
        return new ProjectOverview(UUID.randomUUID(), slug, slug, "ACTIVE", true, 0, false, List.of());
    }
}
