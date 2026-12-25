package com.hopeful117.devlogai.validation.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectOwnershipEligibility;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.validation.dto.request.CreateValidationRequest;
import com.hopeful117.devlogai.validation.dto.response.ValidationResponse;
import com.hopeful117.devlogai.validation.entity.DecisionChannel;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import com.hopeful117.devlogai.validation.service.ProposalDecisionForbiddenException;
import com.hopeful117.devlogai.validation.service.ValidationService;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ValidationControllerWebMvcTest extends ControllerWebMvcTestSupport {
    private static final String ISSUER = "http://devlog.localhost/realms/devlog";
    private static final String SUBJECT = "owner-subject";
    private static final AuthenticatedPrincipal HUMAN =
            new AuthenticatedPrincipal(SUBJECT, PrincipalKind.HUMAN, ISSUER);

    private final ValidationService service = mock(ValidationService.class);
    private final UUID proposalId = UUID.randomUUID();

    @Test
    void shouldReturnConflictWhenProposalWasAlreadyDecided() throws Exception {
        when(service.validate(any(), any())).thenThrow(new ConflictException(
                "Proposal has already been decided"));

        mvc(HUMAN).perform(decide(ProjectOwnershipEligibility.HUMAN_CLIENT_ID))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.message").value("Proposal has already been decided"));
    }

    @Test
    void shouldPassTheVerifiedPrincipalAndIgnoreAReviewerSentByAnOlderClient() throws Exception {
        CreateValidationRequest expected = new CreateValidationRequest(
                proposalId, ValidationDecision.REJECTED, "no");
        when(service.validate(expected, HUMAN)).thenReturn(response());

        mvc(HUMAN).perform(decide(ProjectOwnershipEligibility.HUMAN_CLIENT_ID))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.channel").value("WEB"))
                .andExpect(jsonPath("$.decidedBy").value(SUBJECT));
        verify(service).validate(eq(expected), eq(HUMAN));
    }

    @Test
    void shouldRefuseACallerWithoutAPrincipal() throws Exception {
        mvc(null).perform(decide(ProjectOwnershipEligibility.HUMAN_CLIENT_ID))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(service);
    }

    @Test
    void shouldRefuseTheAgent() throws Exception {
        expectForbidden(new AuthenticatedPrincipal(SUBJECT, PrincipalKind.AI_AGENT, ISSUER),
                ProjectOwnershipEligibility.HUMAN_CLIENT_ID);
    }

    @Test
    void shouldRefuseAnAgentActingForTheOwner() throws Exception {
        expectForbidden(new AuthenticatedPrincipal(SUBJECT, PrincipalKind.HUMAN, ISSUER,
                        "devlog-mcp-actor", "grant", "project", "scope"),
                ProjectOwnershipEligibility.HUMAN_CLIENT_ID);
    }

    @Test
    void shouldRefuseATokenIssuedToAnotherClient() throws Exception {
        expectForbidden(HUMAN, "some-service-client");
    }

    @Test
    void shouldExplainARefusalFromTheOwnershipCheck() throws Exception {
        when(service.validate(any(), any())).thenThrow(new ProposalDecisionForbiddenException());

        mvc(HUMAN).perform(decide(ProjectOwnershipEligibility.HUMAN_CLIENT_ID))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("PROPOSAL_DECISION_FORBIDDEN"));
    }

    @Test
    void shouldExposeReadRoutes() throws Exception {
        UUID id = UUID.randomUUID();
        when(service.getById(id, HUMAN)).thenReturn(response());
        when(service.getByProposalId(proposalId, HUMAN)).thenReturn(response());

        mvc(HUMAN).perform(get("/api/v1/validations/{id}", id)).andExpect(status().isOk());
        mvc(HUMAN).perform(get("/api/v1/validations/proposal/{id}", proposalId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.proposalId").value(proposalId.toString()));
    }

    private void expectForbidden(AuthenticatedPrincipal principal, String client) throws Exception {
        mvc(principal).perform(decide(client))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("PROPOSAL_DECISION_FORBIDDEN"))
                .andExpect(jsonPath("$.message").value(
                        "Only the project owner, signed in to the DevLog web interface, "
                                + "can decide on this proposal."));
        verifyNoInteractions(service);
    }

    private MockMvc mvc(AuthenticatedPrincipal principal) {
        return mockMvc(new ValidationController(service, request -> Optional.ofNullable(principal)));
    }

    private MockHttpServletRequestBuilder decide(String client) {
        Jwt jwt = Jwt.withTokenValue("token").header("alg", "RS256")
                .subject(SUBJECT).issuer(ISSUER)
                .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(300))
                .claim("azp", client).build();
        return post("/api/v1/validations")
                .principal(new JwtAuthenticationToken(jwt))
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"proposalId\":\"%s\",\"decision\":\"REJECTED\",\"comment\":\"no\",\"validatedBy\":\"%s\"}"
                        .formatted(proposalId, UUID.randomUUID()));
    }

    private ValidationResponse response() {
        return new ValidationResponse(UUID.randomUUID(), proposalId, ValidationDecision.REJECTED,
                null, null, "no", DecisionChannel.WEB, SUBJECT);
    }
}
