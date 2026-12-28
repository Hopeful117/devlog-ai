package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessResponse;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.springframework.web.server.ResponseStatusException;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AdrIndexingAdminServiceTest {

    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final UUID SOURCE_ID = UUID.randomUUID();
    private static final UUID GENERATION_ID = UUID.randomUUID();
    private static final String REVISION = "a".repeat(40);
    private static final AuthenticatedPrincipal OWNER =
            new AuthenticatedPrincipal("owner-1", PrincipalKind.HUMAN, "test");

    @Test
    void targetedTriggerSchedulesOneAuthoritativeSourceWithGlobalBackfillDisabled() {
        var authorization = mock(CoreProjectAuthorizationService.class);
        var sources = mock(SourceRepository.class);
        var freshness = mock(com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService.class);
        var runs = mock(CorpusIndexingRunService.class);
        var gitReader = mock(DocumentGitObjectReader.class);
        Source source = Source.builder().id(SOURCE_ID).type(SourceType.GIT_REPOSITORY)
                .active(true).build();
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID))
                .thenReturn(Optional.of(source));
        when(freshness.latest(PROJECT_ID, SOURCE_ID)).thenReturn(Optional.of(freshness(REVISION)));
        when(gitReader.resolve(SOURCE_ID, REVISION, Duration.ofSeconds(5)))
                .thenReturn(new DocumentGitObjectReader.Commit(SOURCE_ID, java.nio.file.Path.of("/tmp/test"), REVISION));
        when(runs.schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true)).thenReturn(GENERATION_ID);
        AdrIndexingAdminService service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, true), gitReader);

        AdrIndexingScheduleResponse result = service.schedule(OWNER, PROJECT_ID, SOURCE_ID);

        assertThat(result.generationId()).isEqualTo(GENERATION_ID);
        assertThat(result.sourceRepositoryId()).isEqualTo(SOURCE_ID);
        assertThat(result.targetRevision()).isEqualTo(REVISION);
        assertThat(result.status()).isEqualTo("ACCEPTED");
        verify(runs).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
        verify(sources, never()).findByTypeAndActiveTrueOrderByProjectIdAscCreatedAtAscIdAsc(
                SourceType.GIT_REPOSITORY);
    }

    @Test
    void disabledTargetedFlagDoesNotScheduleWork() {
        var authorization = mock(CoreProjectAuthorizationService.class);
        var sources = mock(SourceRepository.class);
        var freshness = mock(com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService.class);
        var runs = mock(CorpusIndexingRunService.class);
        var gitReader = mock(DocumentGitObjectReader.class);
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);
        AdrIndexingAdminService service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, false), gitReader);

        assertThatThrownBy(() -> service.schedule(OWNER, PROJECT_ID, SOURCE_ID))
                .isInstanceOf(ResponseStatusException.class)
                .hasMessageContaining("disabled");

        verify(sources, never()).findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID);
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    @Test
    void missingAuthoritativeRevisionDoesNotScheduleWork() {
        var authorization = mock(CoreProjectAuthorizationService.class);
        var sources = mock(SourceRepository.class);
        var freshness = mock(com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService.class);
        var runs = mock(CorpusIndexingRunService.class);
        var gitReader = mock(DocumentGitObjectReader.class);
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID))
                .thenReturn(Optional.of(Source.builder().id(SOURCE_ID)
                        .type(SourceType.GIT_REPOSITORY).active(true).build()));
        when(freshness.latest(PROJECT_ID, SOURCE_ID)).thenReturn(Optional.empty());
        AdrIndexingAdminService service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, true), gitReader);

        assertThatThrownBy(() -> service.schedule(OWNER, PROJECT_ID, SOURCE_ID))
                .isInstanceOf(ResponseStatusException.class)
                .hasMessageContaining("authoritative ingested revision");

        verify(gitReader, never()).resolve(SOURCE_ID, REVISION, Duration.ofSeconds(5));
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    @Test
    void revisionRaceRejectedByExistingRunServiceGuard() {
        var authorization = mock(CoreProjectAuthorizationService.class);
        var sources = mock(SourceRepository.class);
        var freshness = mock(com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService.class);
        var runs = mock(CorpusIndexingRunService.class);
        var gitReader = mock(DocumentGitObjectReader.class);
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID))
                .thenReturn(Optional.of(Source.builder().id(SOURCE_ID)
                        .type(SourceType.GIT_REPOSITORY).active(true).build()));
        when(freshness.latest(PROJECT_ID, SOURCE_ID)).thenReturn(Optional.of(freshness(REVISION)));
        when(gitReader.resolve(SOURCE_ID, REVISION, Duration.ofSeconds(5)))
                .thenReturn(new DocumentGitObjectReader.Commit(SOURCE_ID, java.nio.file.Path.of("/tmp/test"), REVISION));
        when(runs.schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true)).thenReturn(null);
        when(runs.vectorSpaceConfigured()).thenReturn(true);
        AdrIndexingAdminService service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, true), gitReader);

        assertThatThrownBy(() -> service.schedule(OWNER, PROJECT_ID, SOURCE_ID))
                .isInstanceOf(ResponseStatusException.class)
                .hasMessageContaining("revision changed");

        // Story 0268: an unconfigured vector space is reported as such, not as a revision race.
        when(runs.vectorSpaceConfigured()).thenReturn(false);
        assertThatThrownBy(() -> service.schedule(OWNER, PROJECT_ID, SOURCE_ID))
                .isInstanceOf(ResponseStatusException.class)
                .hasMessageContaining("vector space is not configured");
    }

    @Test
    void nonOwnerCannotTriggerSourceLookupOrScheduling() {
        var authorization = mock(CoreProjectAuthorizationService.class);
        var sources = mock(SourceRepository.class);
        var freshness = mock(com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService.class);
        var runs = mock(CorpusIndexingRunService.class);
        var gitReader = mock(DocumentGitObjectReader.class);
        when(authorization.isProjectOwner(OWNER, PROJECT_ID)).thenReturn(false);
        AdrIndexingAdminService service = new AdrIndexingAdminService(
                authorization, sources, freshness, runs,
                new AdrIndexingTriggerProperties(true, true), gitReader);

        assertThatThrownBy(() -> service.schedule(OWNER, PROJECT_ID, SOURCE_ID))
                .isInstanceOf(com.hopeful117.devlogai.shared.exception.EntityNotFoundException.class);

        verify(sources, never()).findByIdAndProject_IdAndActiveTrue(SOURCE_ID, PROJECT_ID);
        verify(runs, never()).schedule(DocumentCorpus.ADR, PROJECT_ID, SOURCE_ID, REVISION, true);
    }

    private static ProjectFreshnessResponse freshness(String ingestedRevision) {
        return new ProjectFreshnessResponse(
                ProjectFreshnessResponse.PROJECTION_VERSION, UUID.randomUUID(), PROJECT_ID,
                new ProjectFreshnessResponse.Source(
                        SOURCE_ID, "repo", "main", "main", "current", ingestedRevision),
                null, null, null, null, null);
    }
}
