package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ResponseStatusException;

import java.util.UUID;
import java.util.function.Supplier;

/**
 * Story 0306: project access for REST routes whose services are also called by Core itself, without a caller.
 * It only applies the rules of {@link CoreProjectAuthorizationService}. A forbidden resource is reported
 * exactly like an unknown one.
 */
@Component
@RequiredArgsConstructor
public class ProjectRouteAccess {
    private final AuthenticatedPrincipalResolver principalResolver;
    private final CoreProjectAuthorizationService authorization;

    /** Same rule as {@link #requireRead}, for a list that must be filtered or an error with its own contract. */
    public boolean canRead(HttpServletRequest request, UUID projectId) {
        return authorization.canReadProposals(principal(request), projectId);
    }

    /** Analyses and promoted knowledge follow the read rule of the proposals they come from (Story 0305). */
    public void requireRead(HttpServletRequest request, UUID projectId, String entity, UUID id) {
        if (!canRead(request, projectId)) {
            throw new EntityNotFoundException(entity, id);
        }
    }

    /** Project changes belong to the human owner; the project is only looked up for a human caller. */
    public AuthenticatedPrincipal requireOwner(HttpServletRequest request, Supplier<UUID> projectId, String entity, UUID id) {
        var principal = principal(request);
        if (!authorization.isHumanCrudPrincipal(principal)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Human project authority is required.");
        }
        if (!authorization.isProjectOwner(principal, projectId.get())) {
            throw new EntityNotFoundException(entity, id);
        }
        return principal;
    }

    /**
     * Story 0309: the Story workflow is also open to the configured agent, on the projects open to it. Everyone else
     * follows {@link #requireOwner}, including a delegation.
     */
    public void requireOwnerOrAgent(HttpServletRequest request, Supplier<UUID> projectId, String entity, UUID id) {
        var principal = principal(request);
        if (!authorization.isConfiguredAgent(principal)) {
            requireOwner(request, projectId, entity, id);
        } else if (!authorization.isConfiguredAgentFor(principal, projectId.get())) {
            throw new EntityNotFoundException(entity, id);
        }
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
