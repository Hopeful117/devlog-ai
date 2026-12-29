package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

/** What the configured agent may ask, once the user confirmed it in the MCP client (ADR-095 D1 and D2). */
@Service
@RequiredArgsConstructor
public class ClientProjectAdministrationService {
    private final ProjectAdministrationService administration;
    private final CoreProjectAuthorizationService authorization;

    /** Read-only. Without the setting, the agent sees the projects already open to it and nothing more. */
    public List<ProjectOverview> list(AuthenticatedPrincipal principal) {
        if (!authorization.isConfiguredAgentWithoutGrant(principal)) {
            throw new ProjectAdministrationForbiddenException();
        }
        return administration.list(authorization.canAdministerProjects(principal)
                ? null : authorization.agentProjectSlugs());
    }

    /** Everything that can be refused is refused here, before the user is asked to confirm. */
    public ProjectOperationPlan preview(ClientProjectOperationRequest request, AuthenticatedPrincipal principal) {
        requireEnabled(principal);
        ProjectOperationPlan plan =
                administration.plan(request.operation(), request.projectSlug(), request.sourceId());
        if (request.operation() == ProjectOperation.DELETE) {
            ProjectAdministrationService.requireNoAcceptedKnowledge(plan);
        }
        return plan;
    }

    public ProjectOperationResult submit(ClientProjectOperationRequest request, AuthenticatedPrincipal principal) {
        requireEnabled(principal);
        if (!request.clientConfirmed()) {
            throw new ProjectAdministrationRefusedException("the operation was not confirmed in the client.");
        }
        return administration.apply(request.operation(), request.projectSlug(), request.sourceId(),
                request.digest(), false, AdministrationChannel.CLIENT_CONFIRMED, principal.principalId());
    }

    private void requireEnabled(AuthenticatedPrincipal principal) {
        if (!authorization.canAdministerProjects(principal)) {
            throw new ProjectAdministrationForbiddenException();
        }
    }
}
