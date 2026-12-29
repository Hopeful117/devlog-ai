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

import static org.assertj.core.api.Assertions.assertThatThrownBy;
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

    @Test
    void withTheSettingOffNothingButTheAgentsOwnProjectsCanBeRead() {
        ClientProjectAdministrationService service = service(false);
        for (ProjectOperation operation : ProjectOperation.values()) {
            assertThatThrownBy(() -> service.preview(request(operation, true), AGENT))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
            assertThatThrownBy(() -> service.submit(request(operation, true), AGENT))
                    .isInstanceOf(ProjectAdministrationForbiddenException.class);
        }
        verifyNoInteractions(administration);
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
        }
        verifyNoInteractions(administration);
        service.list(AGENT);
        verify(administration).list(null);
        service.submit(request(ProjectOperation.ARCHIVE, true), AGENT);
        verify(administration).apply(ProjectOperation.ARCHIVE, "test", null, "digest", false,
                AdministrationChannel.CLIENT_CONFIRMED, "agent");
    }

    @Test
    void refusesBeforeTheDialogWhatClaudeMayNotDelete() {
        when(administration.plan(ProjectOperation.DELETE, "test", null)).thenReturn(new ProjectOperationPlan(
                ProjectOperation.DELETE, new ProjectOverview(UUID.randomUUID(), "test", "Test", "ACTIVE", false, 1,
                List.of()), null, Map.of(), true, "digest"));

        assertThatThrownBy(() -> service(true).preview(request(ProjectOperation.DELETE, false), AGENT))
                .hasMessageContaining("accepted knowledge").hasMessageContaining("compose.sh projects delete");
    }

    @Test
    void anUnconfirmedOperationIsNotApplied() {
        assertThatThrownBy(() -> service(true).submit(request(ProjectOperation.ARCHIVE, false), AGENT))
                .isInstanceOf(ProjectAdministrationRefusedException.class);
        verify(administration, never()).apply(any(), any(), any(), any(), anyBoolean(), any(), any());
    }

    private ClientProjectAdministrationService service(boolean enabled) {
        return new ClientProjectAdministrationService(administration, new CoreProjectAuthorizationService(
                mock(ProjectRepository.class), mock(ProjectMembershipRepository.class), "agent", "devlog-ai", "",
                enabled));
    }

    private static ClientProjectOperationRequest request(ProjectOperation operation, boolean confirmed) {
        return new ClientProjectOperationRequest(operation, "test", null, "digest", confirmed);
    }
}
