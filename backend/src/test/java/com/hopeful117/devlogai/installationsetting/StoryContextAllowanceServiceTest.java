package com.hopeful117.devlogai.installationsetting;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextOutputTokenCeiling;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;

class StoryContextAllowanceServiceTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final AllowanceChangeRequest CHANGE = new AllowanceChangeRequest(6000, 2500);

    private final StoryContextAllowanceStore store = mock(StoryContextAllowanceStore.class);
    private final CoreProjectAuthorizationService authorization = mock(CoreProjectAuthorizationService.class);
    private final AuthenticatedPrincipal owner =
            new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "issuer");

    @BeforeEach
    void enrollOwner() {
        when(store.isActiveOperator(INSTALLATION, "issuer", "owner")).thenReturn(true);
    }

    private StoryContextAllowanceService service(String installation, String issuer) {
        return new StoryContextAllowanceService(store, new StoryContextOutputTokenCeiling("2500"),
                authorization, installation, issuer);
    }

    @Test
    void theOperatorChangesTheValue() {
        service(INSTALLATION, "issuer").changeAsOperator(CHANGE, owner);

        verify(store).append(2500, 6000, "owner", null, "OPERATOR");
    }

    @Test
    void everyoneElseIsRefused() {
        List<AuthenticatedPrincipal> others = List.of(
                new AuthenticatedPrincipal("project-owner", PrincipalKind.HUMAN, "issuer"),
                new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "another-issuer"),
                new AuthenticatedPrincipal("owner", PrincipalKind.AI_AGENT, "issuer"),
                new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "issuer",
                        "actor", "grant", "project", "scope"),
                new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "issuer",
                        "actor", null, null, null));

        for (AuthenticatedPrincipal other : others) {
            assertThatThrownBy(() -> service(INSTALLATION, "issuer").changeAsOperator(CHANGE, other))
                    .isInstanceOf(AllowanceForbiddenException.class);
            assertThatThrownBy(() -> service(INSTALLATION, "issuer").history(other))
                    .isInstanceOf(AllowanceForbiddenException.class);
        }
        verify(store, never()).append(any(), anyInt(), any(), any(), any());
    }

    @Test
    void withoutInstallationIdentityNobodyIsTheOperator() {
        assertThatThrownBy(() -> service("", "issuer").changeAsOperator(CHANGE, owner))
                .isInstanceOf(AllowanceForbiddenException.class);
        assertThat(service(INSTALLATION, "").view(owner).operator()).isFalse();
    }

    @Test
    void theClientConfirmedPathNeedsTheAdministrationSwitchAndAgent() {
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal("mcp-agent", PrincipalKind.AI_AGENT, "issuer",
                "claude-client", null, null, null);
        StoryContextAllowanceService service = service(INSTALLATION, "issuer");

        assertThatThrownBy(() -> service.changeAfterClientConfirmation(CHANGE, agent))
                .isInstanceOf(AllowanceForbiddenException.class);
        verify(store, never()).append(any(), anyInt(), any(), any(), any());

        when(authorization.canAdministerProjects(agent)).thenReturn(true);
        service.changeAfterClientConfirmation(CHANGE, agent);
        verify(store).append(2500, 6000, "mcp-agent", "claude-client", "CLIENT_CONFIRMED");
    }

    @Test
    void anUnchangedValueIsNotRecorded() {
        service(INSTALLATION, "issuer").changeAsOperator(new AllowanceChangeRequest(2500, 2500), owner);

        verify(store, never()).append(any(), anyInt(), any(), any(), any());
    }
}
