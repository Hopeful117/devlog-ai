package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessService;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusService;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class AdrActivationReadinessControllerWebMvcTest extends ControllerWebMvcTestSupport {

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "test");

    private final AuthenticatedPrincipalResolver principalResolver = mock(AuthenticatedPrincipalResolver.class);
    private final AdrActivationReadinessService service = mock(AdrActivationReadinessService.class);
    private final AdrIndexingStatusService statusService = mock(AdrIndexingStatusService.class);
    private final MockMvc mvc = mockMvc(new AdrActivationReadinessController(principalResolver, service, statusService));

    private String path() {
        return "/api/v1/projects/" + PROJECT_ID + "/sources/" + SOURCE_ID + "/retrieval/adr/readiness";
    }

    @Test
    void ownerReceivesBlockedReadinessWithNamedChecks() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(service.check(OWNER, PROJECT_ID, SOURCE_ID)).thenReturn(new AdrActivationReadinessResponse(
                AdrActivationReadinessResponse.Status.BLOCKED,
                List.of(new AdrActivationReadinessResponse.Check("VECTOR_SPACE_CONFIGURED", false, true, "incomplete")),
                null));

        mvc.perform(get(path()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("BLOCKED"))
                .andExpect(jsonPath("$.checks[0].id").value("VECTOR_SPACE_CONFIGURED"))
                .andExpect(jsonPath("$.checks[0].passed").value(false));
    }

    @Test
    void unauthenticatedRequestNeverReachesTheService() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.empty());

        mvc.perform(get(path())).andExpect(status().isUnauthorized());
        verifyNoInteractions(service);
    }

    @Test
    void nonOwnerIsNotFound() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(service.check(OWNER, PROJECT_ID, SOURCE_ID)).thenThrow(new EntityNotFoundException("Project", PROJECT_ID));

        mvc.perform(get(path())).andExpect(status().isNotFound());
    }

    // --- Story 0270 A3-D3: status endpoint ---

    private String statusPath() {
        return "/api/v1/projects/" + PROJECT_ID + "/sources/" + SOURCE_ID + "/retrieval/adr/status";
    }

    @Test
    void ownerReceivesIndexingStatus() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(statusService.status(OWNER, PROJECT_ID, SOURCE_ID)).thenReturn(new AdrIndexingStatusResponse(
                SOURCE_ID, null, java.util.Map.of("PENDING", 3L),
                new AdrIndexingStatusResponse.Quota("gemini", "scope", "AVAILABLE", null, 0, false, null), null, 0));

        mvc.perform(get(statusPath()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.queueByStatus.PENDING").value(3))
                .andExpect(jsonPath("$.quota.state").value("AVAILABLE"));
    }

    @Test
    void statusRequiresAuthenticationAndOwnership() throws Exception {
        when(principalResolver.resolve(any())).thenReturn(Optional.empty());
        mvc.perform(get(statusPath())).andExpect(status().isUnauthorized());

        when(principalResolver.resolve(any())).thenReturn(Optional.of(OWNER));
        when(statusService.status(OWNER, PROJECT_ID, SOURCE_ID)).thenThrow(new EntityNotFoundException("Project", PROJECT_ID));
        mvc.perform(get(statusPath())).andExpect(status().isNotFound());
    }
}
