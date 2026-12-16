package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import org.junit.jupiter.api.Test;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class CoreProjectAuthorizationServiceTest {
    @Test
    void protectedAuthorizationFailsClosedForMissingPrincipal() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai");

        assertThat(service.isAuthorized(null, project("devlog-ai"), "MCP_ENGINEERING_CONTEXT_READ")).isFalse();
        assertThat(service.isAuthorized(null, UUID.randomUUID(), "MCP_ENGINEERING_CONTEXT_READ")).isFalse();
        AuthenticatedPrincipal incompleteDelegation = new AuthenticatedPrincipal(
                "reader", PrincipalKind.HUMAN, "issuer", "agent", null, null, null);
        assertThat(service.isAuthorized(incompleteDelegation, project("devlog-ai"),
                "MCP_ENGINEERING_CONTEXT_READ")).isFalse();
        assertThat(service.isHumanCrudPrincipal(incompleteDelegation)).isFalse();
        assertThat(service.isProjectOwner(incompleteDelegation, UUID.randomUUID())).isFalse();
    }

    @Test
    void projectCrudSeparatesMembershipReadsFromOwnerMutationsAndExcludesDelegation() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        Project project = project("devlog-ai");
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai");
        AuthenticatedPrincipal reader = new AuthenticatedPrincipal("reader", PrincipalKind.HUMAN, "issuer");
        AuthenticatedPrincipal delegated = new AuthenticatedPrincipal(
                "owner", PrincipalKind.HUMAN, "issuer", "agent", "grant",
                project.getId().toString(), "MCP_ENGINEERING_CONTEXT_READ");
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(
                "reader", project.getId(), java.util.List.of(ProjectRole.PROJECT_READER, ProjectRole.PROJECT_OWNER)))
                .thenReturn(true);
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(
                "reader", project.getId(), java.util.List.of(ProjectRole.PROJECT_OWNER)))
                .thenReturn(false);
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(
                "owner", project.getId(), java.util.List.of(ProjectRole.PROJECT_OWNER)))
                .thenReturn(true);

        assertThat(service.hasHumanProjectReadAccess(reader, project)).isTrue();
        assertThat(service.isHumanProjectOwner(reader, project)).isFalse();
        assertThat(service.isHumanProjectOwner(delegated, project)).isFalse();
        assertThat(service.hasHumanProjectReadAccess(delegated, project)).isFalse();
    }

    @Test
    void autonomousAgentCanAccessConfiguredProjectsWithoutDelegation() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        Project project = project("devlog-ai");
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai,other-project");

        assertThat(service.isAuthorized(agent(), project, "MCP_ENGINEERING_CONTEXT_READ")).isTrue();
    }

    @Test
    void autonomousAgentCannotAccessUnconfiguredProject() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        Project project = project("private-project");
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai");

        assertThat(service.isAuthorized(agent(), project, "MCP_ENGINEERING_CONTEXT_READ")).isFalse();
    }

    @Test
    void delegatedPrincipalStillRequiresGrantScopeAndMembership() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        Project project = project("devlog-ai");
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(any(), any(), any())).thenReturn(true);
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai");
        AuthenticatedPrincipal delegated = new AuthenticatedPrincipal(
                "human", PrincipalKind.HUMAN, "keycloak", "opencode-agent",
                "grant", project.getId().toString(), "MCP_ENGINEERING_CONTEXT_READ");

        assertThat(service.isAuthorized(delegated, project, "MCP_ENGINEERING_CONTEXT_READ")).isTrue();
        assertThat(service.isAuthorized(delegated, project, "MCP_STORY_AGENT_EXECUTE")).isFalse();
    }

    /** Story 0270 A3b: only the configured, non-delegated agent on its projects. */
    @Test
    void configuredAgentCheckExcludesReadersOtherAgentsAndOtherProjects() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        Project allowed = project("devlog-ai");
        Project denied = project("private-project");
        when(projects.findById(allowed.getId())).thenReturn(java.util.Optional.of(allowed));
        when(projects.findById(denied.getId())).thenReturn(java.util.Optional.of(denied));
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(any(), any(), any())).thenReturn(true);
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai");

        assertThat(service.isConfiguredAgentFor(agent(), allowed.getId())).isTrue();
        assertThat(service.isConfiguredAgentFor(agent(), denied.getId())).isFalse();
        assertThat(service.isConfiguredAgentFor(
                new AuthenticatedPrincipal("other-agent", PrincipalKind.AI_AGENT, "keycloak"), allowed.getId())).isFalse();
        assertThat(service.isConfiguredAgentFor(
                new AuthenticatedPrincipal("reader", PrincipalKind.HUMAN, "keycloak"), allowed.getId())).isFalse();
        assertThat(service.isConfiguredAgentFor(new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "keycloak", "actor", "grant",
                allowed.getId().toString(), "x"), allowed.getId())).isFalse();
        assertThat(new CoreProjectAuthorizationService(projects, memberships, "", "devlog-ai")
                .isConfiguredAgentFor(agent(), allowed.getId())).isFalse();
    }

    private static Project project(String slug) {
        return Project.builder()
                .id(UUID.randomUUID())
                .name(slug)
                .slug(slug)
                .status(ProjectStatus.ACTIVE)
                .build();
    }

    private static AuthenticatedPrincipal agent() {
        return new AuthenticatedPrincipal("opencode-agent", PrincipalKind.AI_AGENT, "keycloak");
    }
}
