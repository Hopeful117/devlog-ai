package com.hopeful117.devlogai.authorization;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import jakarta.servlet.http.HttpServletRequest;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;

import java.time.Instant;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class CoreProjectAuthorizationServiceTest {
    @Test
    void clientConfirmedDecisionsNeedTheAgentOnAProjectEnabledForBothAccessAndDecisions() {
        ProjectRepository projects = mock(ProjectRepository.class);
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "issuer", "mcp-client", null, null, null);

        assertThat(new CoreProjectAuthorizationService(projects, memberships, "opencode-agent", "devlog-ai")
                .canSubmitClientConfirmedDecisions(agent, project("devlog-ai"))).isFalse();

        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                projects, memberships, "opencode-agent", "devlog-ai,other", "devlog-ai,not-readable");
        assertThat(service.canSubmitClientConfirmedDecisions(agent, project("devlog-ai"))).isTrue();
        assertThat(service.canSubmitClientConfirmedDecisions(agent, project("other"))).isFalse();
        assertThat(service.canSubmitClientConfirmedDecisions(agent, project("not-readable"))).isFalse();
        assertThat(service.canSubmitClientConfirmedDecisions(null, project("devlog-ai"))).isFalse();
        assertThat(service.canSubmitClientConfirmedDecisions(new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.HUMAN, "issuer"), project("devlog-ai"))).isFalse();
        assertThat(service.canSubmitClientConfirmedDecisions(new AuthenticatedPrincipal(
                "another-agent", PrincipalKind.AI_AGENT, "issuer"), project("devlog-ai"))).isFalse();
        assertThat(service.canSubmitClientConfirmedDecisions(new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "issuer", "mcp-client", "grant", null, null),
                project("devlog-ai"))).isFalse();
    }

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

    /** The resolver always names the technical client; that alone is not an incomplete delegation. */
    @Test
    void agentResolvedFromItsClientTokenReadsOnlyItsConfiguredProjects() {
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                mock(ProjectRepository.class), memberships, "agent-principal", "devlog-ai");
        AuthenticatedPrincipal resolved = resolvedAgent("desktop-client,opencode-client", "desktop-client");

        assertThat(resolved.technicalActorId()).isEqualTo("desktop-client");
        assertThat(service.isAuthorized(resolved, project("devlog-ai"), "MCP_ENGINEERING_CONTEXT_READ")).isTrue();
        assertThat(service.isAuthorized(resolved, project("private-project"), "MCP_ENGINEERING_CONTEXT_READ"))
                .isFalse();
        assertThat(service.isProjectOwner(resolved, UUID.randomUUID())).isFalse();
        assertThat(service.isHumanCrudPrincipal(resolved)).isFalse();
    }

    @Test
    void agentWithIncompleteDelegationOrAnotherIdentityIsRefused() {
        ProjectMembershipRepository memberships = mock(ProjectMembershipRepository.class);
        when(memberships.existsByPrincipalIdAndProjectIdAndRoleIn(any(), any(), any())).thenReturn(true);
        Project project = project("devlog-ai");
        String projectId = project.getId().toString();
        CoreProjectAuthorizationService service = new CoreProjectAuthorizationService(
                mock(ProjectRepository.class), memberships, "agent-principal", "devlog-ai");

        for (AuthenticatedPrincipal refused : java.util.List.of(
                agent("agent-principal", null, "grant", null, null),
                agent("agent-principal", "client", null, projectId, null),
                agent("agent-principal", "client", null, null, "MCP_ENGINEERING_CONTEXT_READ"),
                agent("other-agent", "client", null, null, null))) {
            assertThat(service.isAuthorized(refused, project, "MCP_ENGINEERING_CONTEXT_READ"))
                    .as(refused.toString()).isFalse();
        }
        assertThat(new CoreProjectAuthorizationService(mock(ProjectRepository.class), memberships, "", "devlog-ai")
                .isAuthorized(agent("agent-principal", "client", null, null, null), project,
                        "MCP_ENGINEERING_CONTEXT_READ")).isFalse();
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

    private static AuthenticatedPrincipal resolvedAgent(String configuredClients, String client) {
        Jwt jwt = Jwt.withTokenValue("redacted").header("alg", "none").subject("service-account")
                .issuer("https://keycloak/realms/devlog").claim("azp", client)
                .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(300)).build();
        HttpServletRequest request = mock(HttpServletRequest.class);
        when(request.getUserPrincipal()).thenReturn(new JwtAuthenticationToken(jwt, java.util.List.of()));
        return new RequestAuthenticatedPrincipalResolver(
                "https://keycloak/realms/devlog", configuredClients, "agent-principal", "devlog-mcp",
                mock(McpDelegationGrantService.class)).resolve(request).orElseThrow();
    }

    private static AuthenticatedPrincipal agent(
            String principalId, String actor, String grant, String projectId, String scopes) {
        return new AuthenticatedPrincipal(
                principalId, PrincipalKind.AI_AGENT, "keycloak", actor, grant, projectId, scopes);
    }

    private static AuthenticatedPrincipal agent() {
        return new AuthenticatedPrincipal("opencode-agent", PrincipalKind.AI_AGENT, "keycloak");
    }
}
