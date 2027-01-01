package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Set;

/** What the configured agent may ask, once the user confirmed it in the MCP client (ADR-095 D1 and D2). */
@Service
@RequiredArgsConstructor
public class ClientProjectAdministrationService {
    private final ProjectAdministrationService administration;
    private final ProjectCreationService creation;
    private final CoreProjectAuthorizationService authorization;

    /** Read-only. Without the setting, the agent sees the projects already open to it and nothing more. */
    public List<ProjectOverview> list(AuthenticatedPrincipal principal) {
        if (!authorization.isConfiguredAgentWithoutGrant(principal)) {
            throw new ProjectAdministrationForbiddenException();
        }
        Set<String> open = authorization.agentProjectSlugs();
        return administration.list(authorization.canAdministerProjects(principal) ? null : open).stream()
                .map(project -> project.withAgentAccess(open.contains(project.slug()))).toList();
    }

    /** Everything that can be refused is refused here, before the user is asked to confirm. */
    public ProjectOperationPlan preview(ClientProjectOperationRequest request, AuthenticatedPrincipal principal) {
        requireAllowed(request, principal);
        ProjectOperationPlan plan = request.setsRoots()
                ? administration.planRoots(request.projectSlug(), request.sourceId(),
                        new DocumentRoots(request.adrRoot(), request.storyRoot()))
                : administration.plan(request.operation(), request.projectSlug(), request.sourceId());
        if (request.operation() == ProjectOperation.DELETE) {
            ProjectAdministrationService.requireNoAcceptedKnowledge(plan);
        }
        return plan;
    }

    public ProjectOperationResult submit(ClientProjectOperationRequest request, AuthenticatedPrincipal principal) {
        requireAllowed(request, principal);
        requireConfirmed(request.clientConfirmed());
        if (request.setsRoots()) {
            return administration.applyRoots(request.projectSlug(), request.sourceId(),
                    new DocumentRoots(request.adrRoot(), request.storyRoot()), request.digest(),
                    AdministrationChannel.CLIENT_CONFIRMED, principal.principalId());
        }
        return administration.apply(request.operation(), request.projectSlug(), request.sourceId(),
                request.digest(), false, AdministrationChannel.CLIENT_CONFIRMED, principal.principalId());
    }

    /** Contacts the Git host once the caller is allowed, never before. */
    public ProjectCreationPlan previewCreation(ClientProjectCreationRequest request, AuthenticatedPrincipal principal) {
        requireEnabled(principal);
        return creation.plan(request.toCreation(), false);
    }

    public ProjectCreationResult create(ClientProjectCreationRequest request, AuthenticatedPrincipal principal) {
        requireEnabled(principal);
        requireConfirmed(request.clientConfirmed());
        return creation.apply(request.toCreation(), false, request.digest(), AdministrationChannel.CLIENT_CONFIRMED,
                principal.principalId());
    }

    private void requireAllowed(ClientProjectOperationRequest request, AuthenticatedPrincipal principal) {
        requireEnabled(principal);
        if (request.operation().operatorOnly()) {
            throw new ProjectAdministrationRefusedException(
                    "Claude's access is changed only by the operator, with \"compose.sh projects agent\".");
        }
    }

    private static void requireConfirmed(boolean confirmed) {
        if (!confirmed) {
            throw new ProjectAdministrationRefusedException("the operation was not confirmed in the client.");
        }
    }

    private void requireEnabled(AuthenticatedPrincipal principal) {
        if (!authorization.canAdministerProjects(principal)) {
            throw new ProjectAdministrationForbiddenException();
        }
    }
}
