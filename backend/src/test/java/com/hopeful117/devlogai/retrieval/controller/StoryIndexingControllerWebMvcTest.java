package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessService;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusService;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingScheduleResponse;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ENGINEERING_STORY;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Story 0313: the three Story endpoints always name the Story corpus. */
class StoryIndexingControllerWebMvcTest extends ControllerWebMvcTestSupport {

    private static final UUID PROJECT = UUID.randomUUID();
    private static final UUID SOURCE = UUID.randomUUID();
    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "test");
    private static final String BASE = "/api/v1/projects/" + PROJECT + "/sources/" + SOURCE + "/retrieval/stories";

    private final AuthenticatedPrincipalResolver principals = mock(AuthenticatedPrincipalResolver.class);
    private final AdrActivationReadinessService readiness = mock(AdrActivationReadinessService.class);
    private final AdrIndexingStatusService statuses = mock(AdrIndexingStatusService.class);
    private final AdrIndexingAdminService admin = mock(AdrIndexingAdminService.class);
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        mvc = mockMvc(new StoryIndexingController(principals, readiness, statuses, admin));
        when(principals.resolve(any())).thenReturn(Optional.of(OWNER));
    }

    @Test
    void theOwnerReadsReadinessAndStatusAndStartsAnIndex() throws Exception {
        UUID generation = UUID.randomUUID();
        when(readiness.check(ENGINEERING_STORY, OWNER, PROJECT, SOURCE)).thenReturn(new AdrActivationReadinessResponse(
                AdrActivationReadinessResponse.Status.BLOCKED, List.of(), null));
        when(statuses.status(ENGINEERING_STORY, OWNER, PROJECT, SOURCE)).thenReturn(
                new AdrIndexingStatusResponse(SOURCE, null, Map.of(), null, null, 0, true));
        when(admin.schedule(ENGINEERING_STORY, OWNER, PROJECT, SOURCE)).thenReturn(
                new AdrIndexingScheduleResponse(generation, SOURCE, "a".repeat(40), "ACCEPTED"));

        mvc.perform(get(BASE + "/readiness")).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("BLOCKED"));
        mvc.perform(get(BASE + "/status")).andExpect(status().isOk())
                .andExpect(jsonPath("$.explicitStartRequired").value(true));
        mvc.perform(post(BASE + "/backfill")).andExpect(status().isAccepted())
                .andExpect(jsonPath("$.generationId").value(generation.toString()));
    }

    @Test
    void aStartWhileDisabledIsAConflict() throws Exception {
        when(admin.schedule(ENGINEERING_STORY, OWNER, PROJECT, SOURCE)).thenThrow(
                new ResponseStatusException(HttpStatus.CONFLICT, "Targeted Story indexing is disabled"));

        mvc.perform(post(BASE + "/backfill")).andExpect(status().isConflict());
    }

    @Test
    void unauthenticatedRequestsReachNoService() throws Exception {
        when(principals.resolve(any())).thenReturn(Optional.empty());

        mvc.perform(get(BASE + "/readiness")).andExpect(status().isUnauthorized());
        mvc.perform(get(BASE + "/status")).andExpect(status().isUnauthorized());
        mvc.perform(post(BASE + "/backfill")).andExpect(status().isUnauthorized());
        verifyNoInteractions(readiness, statuses, admin);
    }
}
