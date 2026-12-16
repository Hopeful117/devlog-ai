package com.hopeful117.devlogai.project.controller;

import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.exception.ProjectSlugAlreadyExistsException;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;
import java.util.UUID;
import java.util.Optional;
import java.time.Instant;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.core.Authentication;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.Mockito.doThrow;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ProjectControllerWebMvcTest extends ControllerWebMvcTestSupport {

    private ProjectService service;
    private MockMvc mvc;
    private AuthenticatedPrincipal principal;
    private AuthenticatedPrincipalResolver resolver;
    private Authentication authentication;

    @BeforeEach
    void setUp() {
        service = mock(ProjectService.class);
        principal = new AuthenticatedPrincipal("human-1", PrincipalKind.HUMAN, "https://issuer.example");
        resolver = mock(AuthenticatedPrincipalResolver.class);
        when(resolver.resolve(any())).thenReturn(Optional.of(principal));
        Jwt jwt = Jwt.withTokenValue("test").header("alg", "none")
                .subject(principal.principalId())
                .issuer(principal.authenticationSource())
                .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(60))
                .claim("azp", "devlog-core").build();
        authentication = new JwtAuthenticationToken(jwt);
        mvc = mockMvc(new ProjectController(service, resolver));
    }

    @Test
    void shouldExposeProjectLifecycleRoutes() throws Exception {
        ProjectResponse response = ProjectResponse.builder()
                .id(UUID.randomUUID()).name("DevLog AI").slug("devlog-ai")
                .status(ProjectStatus.ACTIVE).build();
        when(service.create(any(), any(), any())).thenReturn(response);
        when(service.getAll(principal)).thenReturn(List.of(response));
        when(service.getBySlug("devlog-ai", principal)).thenReturn(response);
        when(service.update(org.mockito.ArgumentMatchers.eq("devlog-ai"), any(),
                org.mockito.ArgumentMatchers.eq(principal)))
                .thenReturn(response);

        mvc.perform(post("/api/v1/projects").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"DevLog AI\",\"description\":\"Core\"}").principal(authentication))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/projects/devlog-ai"))
                .andExpect(jsonPath("$.status").value("ACTIVE"));
        mvc.perform(get("/api/v1/projects").principal(authentication))
                .andExpect(status().isOk()).andExpect(jsonPath("$[0].slug").value("devlog-ai"));
        mvc.perform(get("/api/v1/projects/devlog-ai").principal(authentication))
                .andExpect(status().isOk()).andExpect(jsonPath("$.name").value("DevLog AI"));
        mvc.perform(put("/api/v1/projects/devlog-ai").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"description\":\"Updated\"}").principal(authentication))
                .andExpect(status().isOk());
        mvc.perform(patch("/api/v1/projects/devlog-ai/archive").principal(authentication))
                .andExpect(status().isNoContent());
        verify(service).archive("devlog-ai", principal);
        mvc.perform(delete("/api/v1/projects/devlog-ai").principal(authentication))
                .andExpect(status().isNoContent());
        verify(service).delete("devlog-ai", principal);
    }

    @Test
    void shouldRejectBlankUpdatedName() throws Exception {
        mvc.perform(put("/api/v1/projects/devlog-ai")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"   \"}").principal(authentication))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
    }

    @Test
    void shouldReturnNotFoundWhenDeletingUnknownProject() throws Exception {
        doThrow(new EntityNotFoundException("Project", "unknown"))
                .when(service).delete("unknown", principal);

        mvc.perform(delete("/api/v1/projects/unknown").principal(authentication))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ENTITY_NOT_FOUND"));
    }

    @Test
    void shouldRejectProjectWithoutName() throws Exception {
        mvc.perform(post("/api/v1/projects").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"description\":\"Missing name\"}").principal(authentication))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400));
    }

    @Test
    void shouldReturnExplicitConflictForDuplicateSlug() throws Exception {
        when(service.create(any(), any(), any())).thenThrow(
                new ProjectSlugAlreadyExistsException("devlog-ai"));

        mvc.perform(post("/api/v1/projects")
                        .header("X-Correlation-ID", "project-conflict-42")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"DevLog AI\",\"description\":\"Core\"}").principal(authentication))
                .andExpect(status().isConflict())
                .andExpect(header().string("X-Correlation-ID", "project-conflict-42"))
                .andExpect(jsonPath("$.code").value("PROJECT_SLUG_ALREADY_EXISTS"))
                .andExpect(jsonPath("$.correlationId").value("project-conflict-42"));
    }
}
