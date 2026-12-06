package com.hopeful117.devlogai.storycontextanalysis.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResponse;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;
import com.hopeful117.devlogai.storycontextanalysis.service.AuthorizedStoryContextSnapshotReader;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAnalysisQueryService;
import com.hopeful117.devlogai.storycontextanalysis.usecase.AnalyzeStoryContextUseCase;
import com.hopeful117.devlogai.shared.exception.handler.GlobalExceptionHandler;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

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
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;

class StoryContextAnalysisControllerTest {
    @Test
    void rejectsAnalysisSubmissionWithoutAuthenticatedPrincipal() throws Exception {
        AnalyzeStoryContextUseCase useCase = mock(AnalyzeStoryContextUseCase.class);
        MockMvc mvc = mvc(useCase, request -> Optional.empty());

        mvc.perform(post("/api/v1/projects/devlog-ai/analyze-context")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isUnauthorized());

        verifyNoInteractions(useCase);
    }

    @Test
    void passesAuthenticatedPrincipalToAnalysisUseCase() throws Exception {
        AnalyzeStoryContextUseCase useCase = mock(AnalyzeStoryContextUseCase.class);
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "keycloak");
        UUID taskId = UUID.randomUUID();
        when(useCase.execute(any(), any(), any(), any(), any(), any(), eq(principal), eq("chatgpt")))
                .thenReturn(taskId);
        MockMvc mvc = mvc(useCase, request -> Optional.of(principal));

        mvc.perform(post("/api/v1/projects/devlog-ai/analyze-context")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"intent\":\"inspect context\"}"))
                .andExpect(status().isAccepted());

        verify(useCase).execute(eq("devlog-ai"), eq(null), eq("inspect context"), any(), any(),
                eq(null), eq(principal), eq("chatgpt"));
    }

    @Test
    void rejectsResultReadWithoutAuthenticatedPrincipal() throws Exception {
        MockMvc mvc = mvc(mock(AnalyzeStoryContextUseCase.class), request -> Optional.empty());

        mvc.perform(get("/api/v1/ai/tasks/{id}/story-context-analysis", UUID.randomUUID()))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void authorizesResultBeforeQueryingIt() throws Exception {
        AuthorizedStoryContextSnapshotReader reader = mock(AuthorizedStoryContextSnapshotReader.class);
        StoryContextAnalysisQueryService query = mock(StoryContextAnalysisQueryService.class);
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "agent", PrincipalKind.AI_AGENT, "keycloak");
        UUID taskId = UUID.randomUUID();
        when(query.findResponseByAiTaskId(taskId)).thenReturn(Optional.empty());
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAnalysisController(
                mock(AnalyzeStoryContextUseCase.class), query, reader,
                request -> Optional.of(principal)))
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(get("/api/v1/ai/tasks/{id}/story-context-analysis", taskId))
                .andExpect(status().isNotFound());

        verify(reader).authorize(principal, taskId);
        verify(query).findResponseByAiTaskId(taskId);
    }

    @Test
    void serializesClaimSupportThroughRestResultEndpoint() throws Exception {
        AuthorizedStoryContextSnapshotReader reader = mock(AuthorizedStoryContextSnapshotReader.class);
        StoryContextAnalysisQueryService query = mock(StoryContextAnalysisQueryService.class);
        AuthenticatedPrincipal principal = new AuthenticatedPrincipal(
                "agent", PrincipalKind.AI_AGENT, "keycloak");
        UUID taskId = UUID.randomUUID();
        var claim = new StoryContextAnalysisResult.ClaimSupport(
                "The source declares a service dependency.",
                "FACTUAL_EXTRACTION",
                java.util.List.of(new EvidenceRef("docker-compose.yml", "docker-compose.yml")),
                StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED,
                null);
        var grounding = new StoryContextAnalysisResult.GroundingMetadata(
                java.util.List.of(new EvidenceRef("docker-compose.yml", "docker-compose.yml")),
                "FACTUAL_EXTRACTION",
                true,
                null,
                java.util.List.of(claim));
        var analysis = new StoryContextAnalysisResult(
                new StoryContextAnalysisResult.ObjectiveUnderstanding(
                        "The source declares a service dependency.",
                        java.util.List.of(), java.util.List.of(), java.util.List.of(), grounding),
                java.util.List.of(), java.util.List.of(), java.util.List.of(), java.util.List.of(),
                java.util.List.of(), java.util.List.of(), java.util.List.of(), java.util.List.of(),
                java.util.List.of(), StoryContextAnalysisResult.Confidence.HIGH,
                new StoryContextAnalysisResult.Provenance("digest", "v1", null),
                new StoryContextAnalysisResult.OutputClassification(java.util.List.of()));
        when(query.findResponseByAiTaskId(taskId))
                .thenReturn(Optional.of(new StoryContextAnalysisResponse(analysis, null)));
        MockMvc mvc = MockMvcBuilders.standaloneSetup(new StoryContextAnalysisController(
                mock(AnalyzeStoryContextUseCase.class), query, reader,
                request -> Optional.of(principal)))
                .setControllerAdvice(new GlobalExceptionHandler()).build();

        mvc.perform(get("/api/v1/ai/tasks/{id}/story-context-analysis", taskId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.analysis.objectiveUnderstanding.grounding.claimSupport[0].claim")
                        .value("The source declares a service dependency."))
                .andExpect(jsonPath("$.analysis.objectiveUnderstanding.grounding.claimSupport[0].status")
                        .value("SUPPORTED"))
                .andExpect(jsonPath("$.analysis.objectiveUnderstanding.grounding.claimSupport[0].evidenceReferences[0].reference")
                        .value("docker-compose.yml"));

        org.mockito.Mockito.verify(reader).authorize(principal, taskId);
    }

    private static MockMvc mvc(AnalyzeStoryContextUseCase useCase,
                               AuthenticatedPrincipalResolver resolver) {
        return MockMvcBuilders.standaloneSetup(new StoryContextAnalysisController(
                useCase, mock(StoryContextAnalysisQueryService.class),
                mock(AuthorizedStoryContextSnapshotReader.class), resolver))
                .setControllerAdvice(new GlobalExceptionHandler()).build();
    }
}
