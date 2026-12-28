package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.service.DocumentGitObjectReader;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.shared.controller.ControllerWebMvcTestSupport;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class AdrIndexingAdminControllerWebMvcTest extends ControllerWebMvcTestSupport {

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final UUID GENERATION_ID = UUID.randomUUID();
    private static final String REVISION = "a".repeat(40);
    private static final AuthenticatedPrincipal OWNER =
            new AuthenticatedPrincipal("owner-1", PrincipalKind.HUMAN, "test");
    private static final AuthenticatedPrincipal READER =
            new AuthenticatedPrincipal("reader-1", PrincipalKind.HUMAN, "test");

    private final AuthenticatedPrincipalResolver principalResolver = mock(AuthenticatedPrincipalResolver.class);
    private final CoreProjectAuthorizationService authorization = mock(CoreProjectAuthorizationService.class);
    private final SourceRepository sources = mock(SourceRepository.class);
    private final ProjectFreshnessService freshness = mock(ProjectFreshnessService.class);
    private final CorpusIndexingRunService runs = mock(CorpusIndexingRunService.class);
    private final DocumentGitObjectReader gitReader = mock(DocumentGitObjectReader.class);
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        var service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, true), gitReader);
        mvc = mockMvc(new AdrIndexingAdminController(principalResolver, service));
        Source eligibleSource = Source.builder().id(SOURCE_ID)
                .type(SourceType.GIT_REPOSITORY).active(true).build();
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID))
                .thenReturn(Optional.of(eligibleSource));
        when(freshness.latest(PROJECT_ID, SOURCE_ID))
                .thenReturn(Optional.of(new com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse(
                        com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse.PROJECTION_VERSION,
                        UUID.randomUUID(), PROJECT_ID,
                        new com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse.Source(
                                SOURCE_ID, "repo", "main", "main", "head", REVISION),
                        null, null, null, null, null)));
        when(gitReader.resolve(SOURCE_ID, REVISION, Duration.ofSeconds(5)))
                .thenReturn(new DocumentGitObjectReader.Commit(
                        SOURCE_ID, java.nio.file.Path.of("/tmp/test-repo"), REVISION));
        when(runs.schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true)).thenReturn(GENERATION_ID);
    }

    @Test
    void unauthenticatedRequestIsRejectedBeforeSourceLookup() throws Exception {
        when(principalResolver.resolve(org.mockito.ArgumentMatchers.any()))
                .thenReturn(Optional.empty());

        mvc.perform(post(path()))
                .andExpect(status().isUnauthorized());

        verify(sources, never()).findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID);
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    @Test
    void nonOwnerCannotScheduleThroughTheRoute() throws Exception {
        when(principalResolver.resolve(org.mockito.ArgumentMatchers.any()))
                .thenReturn(Optional.of(READER));
        when(authorization.isProjectOwner(READER, PROJECT_ID)).thenReturn(false);

        mvc.perform(post(path()))
                .andExpect(status().isNotFound());

        verify(sources, never()).findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID);
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    @Test
    void sourceOutsideRequestedProjectCannotBeScheduledThroughTheRoute() throws Exception {
        when(principalResolver.resolve(org.mockito.ArgumentMatchers.any()))
                .thenReturn(Optional.of(OWNER));
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID))
                .thenReturn(Optional.empty());

        mvc.perform(post(path()))
                .andExpect(status().isNotFound());

        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    @Test
    void ownerReceivesAcceptedResponseForOnlyTheRequestedSource() throws Exception {
        when(principalResolver.resolve(org.mockito.ArgumentMatchers.any()))
                .thenReturn(Optional.of(OWNER));
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);

        mvc.perform(post(path())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"targetRevision\":\"" + "b".repeat(40) + "\"}"))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.generationId").value(GENERATION_ID.toString()))
                .andExpect(jsonPath("$.sourceRepositoryId").value(SOURCE_ID.toString()))
                .andExpect(jsonPath("$.targetRevision").value(REVISION))
                .andExpect(jsonPath("$.status").value("ACCEPTED"));

        verify(runs).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
        verify(sources, never()).findByTypeAndActiveTrueOrderByProjectIdAscCreatedAtAscIdAsc(
                SourceType.GIT_REPOSITORY);
    }

    @Test
    void disabledIndexingFlagRejectsRouteWithoutScheduling() throws Exception {
        var disabledService = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(false, true), gitReader);
        mvc = mockMvc(new AdrIndexingAdminController(principalResolver, disabledService));
        when(principalResolver.resolve(org.mockito.ArgumentMatchers.any()))
                .thenReturn(Optional.of(OWNER));
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);

        mvc.perform(post(path()))
                .andExpect(status().isConflict());

        verify(sources, never()).findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID);
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    private static String path() {
        return "/api/v1/projects/" + PROJECT_ID + "/sources/" + SOURCE_ID
                + "/retrieval/adr/backfill";
    }
}
