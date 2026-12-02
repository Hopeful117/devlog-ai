package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaResumeReason;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaState;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaStatus;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import jakarta.servlet.http.HttpServletRequest;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.test.web.servlet.MockMvc;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class EmbeddingQuotaScopeControllerWebMvcTest extends ControllerWebMvcTestSupport {
    private static final String RESUME_AUTHORITY = "SCOPE_devlog.retrieval.quota.resume";
    private static final String STATUS_PATH = "/api/v1/admin/retrieval/embedding-quota-suspension";
    private static final AuthenticatedPrincipal HUMAN =
            new AuthenticatedPrincipal("operator-1", PrincipalKind.HUMAN, "test-issuer");
    private static final AuthenticatedPrincipal AGENT =
            new AuthenticatedPrincipal("agent-1", PrincipalKind.AI_AGENT, "test-issuer");

    private final AuthenticatedPrincipalResolver principalResolver = mock(AuthenticatedPrincipalResolver.class);
    private final EmbeddingQuotaScopeService quotaService = mock(EmbeddingQuotaScopeService.class);
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        SecurityContextHolder.clearContext();
        mvc = mockMvc(new EmbeddingQuotaScopeController(principalResolver, quotaService));
    }

    @AfterEach
    void clearSecurityContext() {
        SecurityContextHolder.clearContext();
    }

    @Test
    void unauthenticatedStatusRequestIsRejected() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.empty());

        mvc.perform(get(STATUS_PATH))
                .andExpect(status().isUnauthorized());

        verify(quotaService, never()).status();
    }

    @Test
    void humanWithoutDedicatedScopeCannotResume() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(HUMAN));
        authenticateWith("ROLE_ADMIN");

        mvc.perform(resumeRequest())
                .andExpect(status().isForbidden());

        verify(quotaService, never()).authorizeManualResume(any(), any());
    }

    @Test
    void nonHumanWithDedicatedScopeCannotResume() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(AGENT));
        authenticateWith(RESUME_AUTHORITY);

        mvc.perform(resumeRequest())
                .andExpect(status().isForbidden());

        verify(quotaService, never()).authorizeManualResume(any(), any());
    }

    @Test
    void unknownResumeReasonIsRejectedBeforeServiceInvocation() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(HUMAN));
        authenticateWith(RESUME_AUTHORITY);

        mvc.perform(post(STATUS_PATH + "/resume")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"reason\":\"UNRECOGNIZED_REASON\"}"))
                .andExpect(status().isBadRequest());

        verify(quotaService, never()).authorizeManualResume(any(), any());
    }

    @Test
    void authorizedHumanCanRequestOneAuditedManualProbe() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(HUMAN));
        authenticateWith(RESUME_AUTHORITY);
        when(quotaService.authorizeManualResume(HUMAN, EmbeddingQuotaResumeReason.PROVIDER_STATUS_CONFIRMED))
                .thenReturn(new EmbeddingQuotaStatus(
                        "quota-test", "default", EmbeddingQuotaState.SUSPENDED, "QUOTA_RATE_LIMIT",
                        Instant.parse("2026-12-01T12:00:00Z"), null, false, true, 3,
                        "QUOTA_RATE_LIMIT", "RESOURCE_EXHAUSTED", 429,
                        Instant.parse("2026-12-01T12:01:00Z")));

        mvc.perform(resumeRequest())
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.manualResumeAuthorized").value(true))
                .andExpect(jsonPath("$.state").value("SUSPENDED"));

        verify(quotaService).authorizeManualResume(HUMAN, EmbeddingQuotaResumeReason.PROVIDER_STATUS_CONFIRMED);
    }

    private static org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder resumeRequest() {
        return post(STATUS_PATH + "/resume")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reason\":\"PROVIDER_STATUS_CONFIRMED\"}");
    }

    private static void authenticateWith(String authority) {
        SecurityContextHolder.getContext().setAuthentication(
                new UsernamePasswordAuthenticationToken(
                        "test-user", "n/a", List.of(new SimpleGrantedAuthority(authority))));
    }

    // --- Story 0270 A5-D2: opt-in agent resume ---

    private MockMvc agentMvc(boolean enabled) {
        var authorization = new com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService(
                mock(com.hopeful117.devlogai.project.repository.ProjectRepository.class),
                mock(com.hopeful117.devlogai.authorization.ProjectMembershipRepository.class), "agent-1", "devlog-ai");
        return mockMvc(new EmbeddingQuotaScopeController(principalResolver, quotaService, authorization, enabled));
    }

    private org.springframework.test.web.servlet.ResultActions resumeAs(MockMvc target) throws Exception {
        return target.perform(post(STATUS_PATH + "/resume")
                .contentType(org.springframework.http.MediaType.APPLICATION_JSON)
                .content("{\"reason\":\"OPERATOR_REVIEWED\"}"));
    }

    @Test
    void configuredAgentMayResumeOnlyWhenOptedIn() throws Exception {
        when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(AGENT));
        when(quotaService.authorizeManualResume(AGENT, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, true))
                .thenReturn(null);

        resumeAs(agentMvc(true)).andExpect(status().isAccepted());
        verify(quotaService).authorizeManualResume(AGENT, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, true);

        resumeAs(agentMvc(false)).andExpect(status().isForbidden());
        verify(quotaService, never()).authorizeManualResume(AGENT, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED);
    }

    @Test
    void unknownOrDelegatedAgentCannotResumeEvenWhenOptedIn() throws Exception {
        var unknown = new AuthenticatedPrincipal("rogue", PrincipalKind.AI_AGENT, "test-issuer");
        var delegated = new AuthenticatedPrincipal("agent-1", PrincipalKind.AI_AGENT, "test-issuer",
                "actor", "grant", "project", "scope");
        for (AuthenticatedPrincipal principal : java.util.List.of(unknown, delegated)) {
            when(principalResolver.resolve(any(HttpServletRequest.class))).thenReturn(Optional.of(principal));
            resumeAs(agentMvc(true)).andExpect(status().isForbidden());
        }
        verify(quotaService, never()).authorizeManualResume(any(), any(), org.mockito.ArgumentMatchers.anyBoolean());
    }
}
