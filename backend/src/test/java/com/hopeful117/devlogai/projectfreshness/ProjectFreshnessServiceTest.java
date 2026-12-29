package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.collection.workspace.ResolvedSourceRevision;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class ProjectFreshnessServiceTest {
    private static final String A = "a".repeat(40);
    private static final String B = "b".repeat(40);

    private final ProjectRepository projects = mock(ProjectRepository.class);
    private final SourceRepository sources = mock(SourceRepository.class);
    private final WorkspaceManager workspaces = mock(WorkspaceManager.class);
    private final ProjectFreshnessPersistenceService persistence =
            mock(ProjectFreshnessPersistenceService.class);
    private final FollowedRepositoryState followed = mock(FollowedRepositoryState.class);
    private final ProjectFreshnessService service =
            new ProjectFreshnessService(projects, sources, workspaces, persistence,
                    new ProjectFreshnessClassifier(), followed);

    @Test
    void shouldResolveOutsidePersistenceAndSaveSuccessfulCheck() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY).build();
        when(projects.existsById(projectId)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.resolveCurrentRevision(source)).thenReturn(
                new ResolvedSourceRevision(sourceId, "origin/main", "a".repeat(40)));
        when(persistence.save(eq(projectId), eq(sourceId), eq("origin/main"),
                eq("a".repeat(40)), any())).thenReturn(stored(projectId, sourceId, A, A, A));

        assertNotNull(service.check(projectId, sourceId));
        verify(workspaces).resolveCurrentRevision(source);
        verify(persistence).save(eq(projectId), eq(sourceId), eq("origin/main"),
                eq("a".repeat(40)), any());
    }

    @Test
    void shouldTranslateGitFailureAndNeverPersistIt() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY).build();
        when(projects.existsById(projectId)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.resolveCurrentRevision(source)).thenThrow(new RuntimeException("secret"));

        var error = assertThrows(SourceRevisionUnavailableException.class,
                () -> service.check(projectId, sourceId));
        assertFalse(error.getMessage().contains("secret"));
        verifyNoInteractions(persistence);
    }

    @Test
    void shouldRecordExternallyObservedRevisionThroughExistingClassification() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY).defaultBranch("main").build();
        when(projects.existsById(projectId)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(persistence.save(eq(projectId), eq(sourceId), eq("origin/main"),
                eq("c".repeat(40)), any())).thenReturn(mock(ProjectFreshnessResponse.class));

        assertNotNull(service.recordObservedRevision(projectId, sourceId, "c".repeat(40)));
        verifyNoInteractions(workspaces);
    }

    @Test
    void shouldRejectObservationsForUnknownSources() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        when(projects.existsById(projectId)).thenReturn(true);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.empty());
        assertThrows(EntityNotFoundException.class,
                () -> service.recordObservedRevision(projectId, sourceId, "a".repeat(40)));
        verifyNoInteractions(persistence);
    }

    @Test
    void shouldSummarizeCheckedAndUncheckedActiveSourcesWithoutGit() {
        UUID projectId = UUID.randomUUID();
        Source first = Source.builder().id(UUID.randomUUID()).build();
        Source second = Source.builder().id(UUID.randomUUID()).build();
        when(projects.existsById(projectId)).thenReturn(true);
        when(sources.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(first, second));
        when(persistence.latest(projectId, first.getId()))
                .thenReturn(Optional.of(stored(projectId, first.getId(), A, A, A)));
        when(persistence.latest(projectId, second.getId())).thenReturn(Optional.empty());

        ProjectFreshnessSummary summary = service.summary(projectId);
        assertEquals(1, summary.checkedSources().size());
        assertEquals(1, summary.uncheckedSourceCount());
        verifyNoInteractions(workspaces);
    }

    @Test
    void shouldCountALateIndexOnlyWhenIndexingIsEnabled() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        when(persistence.latest(projectId, sourceId)).thenReturn(Optional.of(stored(projectId, sourceId, A, A, A)));
        when(followed.adrIndexedRevision(projectId, sourceId, A)).thenReturn(Optional.of(B));

        assertEquals(ProjectFreshnessStatus.CURRENT, latest(projectId, sourceId).status());
        assertNull(latest(projectId, sourceId).source().indexedRevision());

        when(followed.adrIndexEnabled()).thenReturn(true);
        assertEquals(ProjectFreshnessStatus.PARTIALLY_FRESH, latest(projectId, sourceId).status());
        assertEquals(List.of(FreshnessDelay.ADR_INDEX), latest(projectId, sourceId).behind());
        assertEquals(B, latest(projectId, sourceId).source().indexedRevision());

        when(followed.adrIndexedRevision(projectId, sourceId, A)).thenReturn(Optional.empty());
        assertEquals(List.of(FreshnessDelay.ADR_INDEX), latest(projectId, sourceId).behind());

        when(followed.adrIndexedRevision(projectId, sourceId, A)).thenReturn(Optional.of(A));
        assertEquals(ProjectFreshnessStatus.CURRENT, latest(projectId, sourceId).status());
    }

    @Test
    void shouldNotBeCurrentWhenObservingFailsForLong() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        when(persistence.latest(projectId, sourceId)).thenReturn(Optional.of(stored(projectId, sourceId, A, A, A)));
        when(followed.observationNeedsAttention(sourceId)).thenReturn(true);

        assertEquals(ProjectFreshnessStatus.PARTIALLY_FRESH, latest(projectId, sourceId).status());
        assertEquals(List.of(FreshnessDelay.OBSERVATION), latest(projectId, sourceId).behind());
        verifyNoInteractions(workspaces);
    }

    private ProjectFreshnessResponse latest(UUID projectId, UUID sourceId) {
        return service.latest(projectId, sourceId).orElseThrow();
    }

    private static ProjectFreshnessResponse stored(UUID projectId, UUID sourceId, String observed, String ingested,
            String analyzed) {
        return new ProjectFreshnessResponse(ProjectFreshnessResponse.PROJECTION_VERSION, UUID.randomUUID(), projectId,
                new ProjectFreshnessResponse.Source(sourceId, "repo", "main", "origin/main", observed, ingested),
                java.time.Instant.EPOCH, null, null,
                new ProjectFreshnessResponse.Baseline(UUID.randomUUID(), null, analyzed), null);
    }
}
