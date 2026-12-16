package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.projectcontext.controller.ProjectContextController;
import com.hopeful117.devlogai.projectcontext.mapper.ProjectContextContractMapper;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import jakarta.servlet.http.HttpServletRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;

import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ProjectContextControllerWebMvcTest extends ControllerWebMvcTestSupport {
    private final UUID projectId = UUID.randomUUID();
    private final AuthenticatedPrincipal principal =
            new AuthenticatedPrincipal("human-1", PrincipalKind.HUMAN, "issuer");
    private ProjectContextProvider provider;
    private ProjectContextContractMapper mapper;
    private ProjectService projects;
    private AuthenticatedPrincipalResolver resolver;
    private CoreProjectAuthorizationService authorization;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        provider = mock(ProjectContextProvider.class);
        mapper = mock(ProjectContextContractMapper.class);
        projects = mock(ProjectService.class);
        resolver = mock(AuthenticatedPrincipalResolver.class);
        authorization = mock(CoreProjectAuthorizationService.class);
        mvc = mockMvc(new ProjectContextController(provider, mapper, projects, resolver, authorization));
        when(projects.getBySlugForCoreAuthorization("devlog-ai")).thenReturn(
                ProjectResponse.builder().id(projectId).slug("devlog-ai").build());
        when(resolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(principal));
    }

    @Test
    void unresolvedPrincipalIsRejectedBeforeProjectLookupOrContextBuild() throws Exception {
        when(resolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.empty());

        mvc.perform(get("/api/v1/projects/devlog-ai/context"))
                .andExpect(status().isUnauthorized());

        verifyNoInteractions(projects, provider, mapper, authorization);
    }

    @Test
    void nonMemberIsConcealedBeforeContextBuild() throws Exception {
        when(authorization.isAuthorized(principal, projectId, "MCP_ENGINEERING_CONTEXT_READ"))
                .thenReturn(false);

        mvc.perform(get("/api/v1/projects/devlog-ai/context"))
                .andExpect(status().isNotFound());

        verify(projects).getBySlugForCoreAuthorization("devlog-ai");
        verifyNoInteractions(provider, mapper);
    }

    @Test
    void authorizedMemberReceivesMappedContext() throws Exception {
        ProjectContextSnapshot snapshot = mock(ProjectContextSnapshot.class);
        ProjectContext context = new ProjectContext(projectId, "DevLog AI", "devlog-ai", null, "ACTIVE", java.util.List.of());
        when(authorization.isAuthorized(principal, projectId, "MCP_ENGINEERING_CONTEXT_READ"))
                .thenReturn(true);
        when(provider.build(projectId)).thenReturn(snapshot);
        when(mapper.toContract(snapshot)).thenReturn(context);

        mvc.perform(get("/api/v1/projects/devlog-ai/context"))
                .andExpect(status().isOk());

        verify(provider).build(projectId);
        verify(mapper).toContract(snapshot);
    }
}
