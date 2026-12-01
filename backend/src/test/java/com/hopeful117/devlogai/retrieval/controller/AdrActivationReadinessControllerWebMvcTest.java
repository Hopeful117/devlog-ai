package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessService;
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
    private final MockMvc mvc = mockMvc(new AdrActivationReadinessController(principalResolver, service));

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
}
