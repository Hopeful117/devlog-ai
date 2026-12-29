package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

/** Core-owned project authorization for human, delegated, and autonomous callers. */
@Service
public class CoreProjectAuthorizationService {
    private static final String PROPOSAL_READ_SCOPE = "MCP_ENGINEERING_CONTEXT_READ";

    private final ProjectRepository projectRepository;
    private final ProjectMembershipRepository membershipRepository;
    private final String agentPrincipalId;
    private final Set<String> agentProjectSlugs;
    private final Set<String> clientDecisionProjectSlugs;
    private final boolean clientProjectAdministration;

    public CoreProjectAuthorizationService(
            ProjectRepository projectRepository,
            ProjectMembershipRepository membershipRepository,
            String agentPrincipalId,
            String agentProjects) {
        this(projectRepository, membershipRepository, agentPrincipalId, agentProjects, "");
    }

    public CoreProjectAuthorizationService(
            ProjectRepository projectRepository,
            ProjectMembershipRepository membershipRepository,
            String agentPrincipalId,
            String agentProjects,
            String clientDecisionProjects) {
        this(projectRepository, membershipRepository, agentPrincipalId, agentProjects, clientDecisionProjects, false);
    }

    @Autowired
    public CoreProjectAuthorizationService(
            ProjectRepository projectRepository,
            ProjectMembershipRepository membershipRepository,
            @Value("${devlog.security.mcp.agent-principal-id:}") String agentPrincipalId,
            @Value("${devlog.security.mcp.agent-projects:}") String agentProjects,
            @Value("${devlog.security.mcp.client-decision-projects:}") String clientDecisionProjects,
            @Value("${devlog.security.mcp.project-administration-enabled:false}")
            boolean clientProjectAdministration) {
        this.projectRepository = projectRepository;
        this.membershipRepository = membershipRepository;
        this.agentPrincipalId = agentPrincipalId == null ? "" : agentPrincipalId.trim();
        this.agentProjectSlugs = parseProjectSlugs(agentProjects);
        this.clientDecisionProjectSlugs = parseProjectSlugs(clientDecisionProjects);
        this.clientProjectAdministration = clientProjectAdministration;
    }

    public boolean isAuthorized(AuthenticatedPrincipal principal, Project project, String requiredScope) {
        if (principal == null) {
            return false;
        }
        if (isConfiguredAgent(principal) && hasNoGrantMetadata(principal)) {
            return isOpenToAgent(project);
        }
        if (hasPartialDelegation(principal)) {
            return false;
        }
        if (principal.isDelegated()) {
            return project.getId().toString().equals(principal.delegatedProjectId())
                    && principal.hasDelegatedScope(requiredScope)
                    && hasMembership(principal, project.getId());
        }
        return hasMembership(principal, project.getId());
    }

    public boolean isAuthorized(AuthenticatedPrincipal principal, UUID projectId, String requiredScope) {
        return projectRepository.findById(projectId)
                .map(project -> isAuthorized(principal, project, requiredScope))
                .orElse(false);
    }

    /**
     * Story 0305: proposals, their evidence and their decisions are project context, so reading them
     * requires what reading the engineering context requires, including for a delegation.
     */
    public boolean canReadProposals(AuthenticatedPrincipal principal, Project project) {
        return isAuthorized(principal, project, PROPOSAL_READ_SCOPE);
    }

    public boolean canReadProposals(AuthenticatedPrincipal principal, UUID projectId) {
        return isAuthorized(principal, projectId, PROPOSAL_READ_SCOPE);
    }

    /** Story 0305: the human owner, or the configured agent on the projects open to it; never a delegation. */
    public boolean canCreateProposals(AuthenticatedPrincipal principal, Project project) {
        return isHumanProjectOwner(principal, project)
                || (isConfiguredAgent(principal) && canReadProposals(principal, project));
    }

    public boolean isProjectOwner(AuthenticatedPrincipal principal, UUID projectId) {
        return principal != null
                && principal.kind() == PrincipalKind.HUMAN
                && hasNoDelegationMetadata(principal)
                && projectRepository.existsById(projectId)
                && membershipRepository.existsByPrincipalIdAndProjectIdAndRole(
                        principal.principalId(), projectId, ProjectRole.PROJECT_OWNER);
    }

    /** Human project metadata visibility for the explicitly authorized Project CRUD contract. */
    public boolean hasHumanProjectReadAccess(AuthenticatedPrincipal principal, Project project) {
        return isHumanCrudPrincipal(principal)
                && hasMembership(principal, project.getId());
    }

    /** Project mutations are owner-only; reader membership and delegated/technical identity do not suffice. */
    public boolean isHumanProjectOwner(AuthenticatedPrincipal principal, Project project) {
        return isHumanCrudPrincipal(principal)
                && membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                        principal.principalId(), project.getId(),
                        java.util.List.of(ProjectRole.PROJECT_OWNER));
    }

    public boolean isHumanCrudPrincipal(AuthenticatedPrincipal principal) {
        return principal != null
                && principal.kind() == PrincipalKind.HUMAN
                && hasNoDelegationMetadata(principal);
    }

    private boolean hasNoDelegationMetadata(AuthenticatedPrincipal principal) {
        return principal.technicalActorId() == null && hasNoGrantMetadata(principal);
    }

    /** The technical actor only names the calling client; the grant, project and scopes delegate. */
    private boolean hasNoGrantMetadata(AuthenticatedPrincipal principal) {
        return principal.delegationGrantId() == null
                && principal.delegatedProjectId() == null
                && principal.delegatedScopes() == null;
    }

    private boolean hasPartialDelegation(AuthenticatedPrincipal principal) {
        boolean hasAny = principal.technicalActorId() != null || principal.delegationGrantId() != null
                || principal.delegatedProjectId() != null || principal.delegatedScopes() != null;
        return hasAny && !principal.isDelegated();
    }

    /**
     * Story 0270 A3b: true only for the configured MCP agent principal (non-delegated
     * {@code AI_AGENT}) on a project open to it: see {@link #agentProjectSlugs}.
     * Unlike {@link #isAuthorized}, project readers and unknown agents never qualify.
     */
    public boolean isConfiguredAgentFor(AuthenticatedPrincipal principal, UUID projectId) {
        if (principal == null || principal.isDelegated() || principal.kind() != PrincipalKind.AI_AGENT
                || agentPrincipalId.isBlank() || !agentPrincipalId.equals(principal.principalId())) {
            return false;
        }
        return projectRepository.findById(projectId)
                .map(this::isOpenToAgent)
                .orElse(false);
    }

    /**
     * ADR-094 D4: the configured agent may submit decisions confirmed in the MCP client only on a project
     * listed in {@code devlog.security.mcp.client-decision-projects}, which is empty by default. The
     * project must also be open to the agent, but that access alone never allows a decision.
     */
    public boolean canSubmitClientConfirmedDecisions(AuthenticatedPrincipal principal, Project project) {
        return isConfiguredAgent(principal) && hasNoGrantMetadata(principal)
                && isOpenToAgent(project)
                && clientDecisionProjectSlugs.contains(project.getSlug());
    }

    /**
     * ADR-095 D1: the configured agent, once the installation enabled it. It covers every project, including
     * those without an owner, because the setting stands for the installation's operator, not for a membership.
     */
    public boolean canAdministerProjects(AuthenticatedPrincipal principal) {
        return clientProjectAdministration && isConfiguredAgentWithoutGrant(principal);
    }

    public boolean isConfiguredAgentWithoutGrant(AuthenticatedPrincipal principal) {
        return isConfiguredAgent(principal) && hasNoGrantMetadata(principal);
    }

    /** The configured list, plus the projects opened in Core itself (ADR-096 D3). */
    public Set<String> agentProjectSlugs() {
        Set<String> slugs = new HashSet<>(agentProjectSlugs);
        slugs.addAll(projectRepository.findSlugsOpenedToAgent());
        return slugs;
    }

    private boolean isOpenToAgent(Project project) {
        return agentProjectSlugs.contains(project.getSlug())
                || projectRepository.findSlugsOpenedToAgent().contains(project.getSlug());
    }

    /** Story 0270 A5-D2: the configured, non-delegated MCP agent principal (no project scope). */
    public boolean isConfiguredAgent(AuthenticatedPrincipal principal) {
        return principal != null && !principal.isDelegated() && principal.kind() == PrincipalKind.AI_AGENT
                && !agentPrincipalId.isBlank() && agentPrincipalId.equals(principal.principalId());
    }

    private boolean hasMembership(AuthenticatedPrincipal principal, UUID projectId) {
        return membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                principal.principalId(), projectId,
                java.util.List.of(ProjectRole.PROJECT_READER, ProjectRole.PROJECT_OWNER));
    }

    private Set<String> parseProjectSlugs(String configuredProjects) {
        if (configuredProjects == null || configuredProjects.isBlank()) {
            return Set.of();
        }
        return Arrays.stream(configuredProjects.split(","))
                .map(String::trim)
                .filter(value -> !value.isBlank())
                .collect(Collectors.toUnmodifiableSet());
    }
}
