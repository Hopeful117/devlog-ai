package com.hopeful117.devlogai.validation.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import com.hopeful117.devlogai.validation.dto.response.ClientDecisionBatchResponse;
import com.hopeful117.devlogai.validation.service.ClientConfirmedDecisionService;
import com.hopeful117.devlogai.validation.service.ProposalBatchRefusedException;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.ResultActions;

import java.util.Collections;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ClientConfirmedDecisionControllerWebMvcTest extends ControllerWebMvcTestSupport {
    private static final AuthenticatedPrincipal AGENT =
            new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer");
    private static final String ITEM = "{\"proposalId\":\"%s\",\"decision\":\"REJECTED\"%s}";

    private final ClientConfirmedDecisionService service = mock(ClientConfirmedDecisionService.class);
    private final UUID project = UUID.randomUUID();

    @Test
    void submitsWithTheAuthenticatedPrincipal() throws Exception {
        when(service.submit(eq(project), any(), eq(AGENT))).thenReturn(new ClientDecisionBatchResponse(List.of()));

        send("", AGENT, batch(20, "")).andExpect(status().isCreated());
        verify(service).submit(eq(project), argThat(value ->
                value.clientConfirmed() && value.decisions().size() == 20), eq(AGENT));
    }

    @Test
    void refusesAnUnauthenticatedCaller() throws Exception {
        send("", null, batch(1, "")).andExpect(status().isUnauthorized());
        send("/preview", null, batch(1, "")).andExpect(status().isUnauthorized());
        verifyNoInteractions(service);
    }

    @Test
    void refusesABatchThatCouldNotBeShownInFull() throws Exception {
        for (String path : List.of("", "/preview")) {
            send(path, AGENT, batch(21, "")).andExpect(status().isBadRequest());
            send(path, AGENT, batch(0, "")).andExpect(status().isBadRequest());
            send(path, AGENT, "{\"clientConfirmed\":true}").andExpect(status().isBadRequest());
            send(path, AGENT, batch(1, ",\"comment\":\"" + "x".repeat(301) + "\""))
                    .andExpect(status().isBadRequest());
        }
        verifyNoInteractions(service);
    }

    @Test
    void namesTheProposalThatCausedARefusal() throws Exception {
        UUID proposal = UUID.randomUUID();
        when(service.submit(any(), any(), any())).thenThrow(
                new ProposalBatchRefusedException(proposal, "Proposal has already been decided"));

        send("", AGENT, batch(1, "")).andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PROPOSAL_BATCH_REFUSED"))
                .andExpect(jsonPath("$.message").value("No decision was recorded. Proposal " + proposal
                        + ": Proposal has already been decided"));
    }

    private ResultActions send(String path, AuthenticatedPrincipal principal, String body) throws Exception {
        return mockMvc(new ClientConfirmedDecisionController(service, request -> Optional.ofNullable(principal)))
                .perform(post("/api/v1/projects/{id}/client-confirmed-decisions" + path, project)
                        .contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private static String batch(int size, String extra) {
        return "{\"clientConfirmed\":true,\"decisions\":[" + String.join(",",
                Collections.nCopies(size, ITEM.formatted(UUID.randomUUID(), extra))) + "]}";
    }
}
