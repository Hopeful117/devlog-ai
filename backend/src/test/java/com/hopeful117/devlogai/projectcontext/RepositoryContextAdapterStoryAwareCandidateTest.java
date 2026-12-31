package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.Analysis;
import com.hopeful117.devlogai.analysis.repository.AnalysisRepository;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.fact.entity.Fact;
import com.hopeful117.devlogai.fact.entity.FactType;
import com.hopeful117.devlogai.fact.repository.FactRepository;
import com.hopeful117.devlogai.history.repository.ProjectCommitRepository;
import com.hopeful117.devlogai.insight.entity.InsightStatus;
import com.hopeful117.devlogai.insight.repository.InsightRepository;
import com.hopeful117.devlogai.observation.entity.Observation;
import com.hopeful117.devlogai.observation.entity.ObservationType;
import com.hopeful117.devlogai.observation.repository.ObservationRepository;
import com.hopeful117.devlogai.profile.dto.ProjectProfileResponse;
import com.hopeful117.devlogai.profile.model.ProfileCompletenessStatus;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextService;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.source.exception.SourceSelectionException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.domain.PageRequest;

import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.lenient;

@ExtendWith(MockitoExtension.class)
class RepositoryContextAdapterStoryAwareCandidateTest {

    private static final UUID PROJECT_ID = UUID.fromString("10000000-0000-0000-0000-000000000115");
    private static final UUID ANALYSIS_ID = UUID.fromString("20000000-0000-0000-0000-000000000115");
    private static final UUID STORY_ID = UUID.fromString("30000000-0000-0000-0000-000000000115");
    private static final UUID DEFAULT_SOURCE_ID = UUID.fromString(
            "50000000-0000-0000-0000-000000000100");

    @Mock ProjectContextProvider projectContextProvider;
    @Mock RepositoryContextService repositoryContextService;
    @Mock InsightRepository insightRepository;
    @Mock FactRepository factRepository;
    @Mock ObservationRepository observationRepository;
    @Mock ProjectCommitRepository commitRepository;
    @Mock ProjectFreshnessService freshnessService;
    @Mock SourceRepository sourceRepository;
    @Mock WorkspaceManager workspaceManager;
    @Mock AnalysisRepository analysisRepository;

    private RepositoryContextAdapter adapter;

    @BeforeEach
    void setUp() {
        adapter = new RepositoryContextAdapter(projectContextProvider, repositoryContextService,
                insightRepository, factRepository, observationRepository, commitRepository,
                freshnessService, sourceRepository, workspaceManager);
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                PROJECT_ID, List.of(InsightStatus.ACTIVE))).thenReturn(List.of());
        lenient().when(repositoryContextService.build(any(), any(), any(), anyList()))
                .thenReturn(emptyRepositoryContext());
        var source = Source.builder().id(DEFAULT_SOURCE_ID).build();
        var workspace = new SynchronizedWorkspace(DEFAULT_SOURCE_ID,
                java.nio.file.Path.of("/tmp/workspace"), "c".repeat(40));
        lenient().when(sourceRepository
                .findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(PROJECT_ID))
                .thenReturn(List.of(source));
        lenient().when(workspaceManager.synchronize(source, null)).thenReturn(workspace);
        lenient().when(repositoryContextService.build(any(), any(), any(), anyList(), anyList(), any()))
                .thenReturn(emptyRepositoryContext());
    }

    @Test
    void storyAndRequestedFileRelevanceAreAppliedBeforeFactCandidateCap() {
        List<Fact> candidates = new ArrayList<>();
        for (int index = 0; index < 8; index++) {
            candidates.add(fact(index + 1, "engineering generic " + index,
                    "collector", "docs/generic-" + index + ".md",
                    Instant.parse("2026-01-02T00:00:00Z").plusSeconds(index)));
        }
        Fact olderRelevant = fact(20, "OAuth boundary", "backend/security/OAuthGateway.java",
                "backend/security/OAuthGateway.java", Instant.parse("2025-01-01T00:00:00Z"));
        candidates.add(olderRelevant);
        when(factRepository.findByAnalysisIdOrderByDetectedAtDescIdDesc(
                eq(ANALYSIS_ID), eq(PageRequest.of(0, 200)))).thenReturn(candidates);
        when(observationRepository.findByAnalysisIdOrderByCreatedAtDescIdDesc(
                eq(ANALYSIS_ID), eq(PageRequest.of(0, 200)))).thenReturn(List.of());

        adapter.buildRepositoryContext(PROJECT_ID, "engineering-story-context-analysis",
                snapshot(), List.of("backend/security/OAuthGateway.java"), STORY_ID);

        AnalysisContext selectedContext = capturedContext();
        assertEquals(8, selectedContext.facts().size());
        assertEquals(olderRelevant.getId(), selectedContext.facts().getFirst().id());
        assertTrue(selectedContext.facts().stream()
                .anyMatch(fact -> fact.id().equals(olderRelevant.getId())));
        verify(factRepository).findByAnalysisIdOrderByDetectedAtDescIdDesc(
                ANALYSIS_ID, PageRequest.of(0, 200));
    }

    @Test
    void storyContextPassesResolvedRevisionScopeToRepositoryContext() {
        UUID sourceId = UUID.fromString("50000000-0000-0000-0000-000000000115");
        String revision = "a".repeat(40);
        var source = Source.builder().id(sourceId).build();
        var workspace = new SynchronizedWorkspace(sourceId, java.nio.file.Path.of("/tmp/workspace"), revision);
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(PROJECT_ID))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);
        when(repositoryContextService.build(any(), any(), any(), anyList(), anyList(), any()))
                .thenReturn(emptyRepositoryContext());

        var story = new ProjectContextSnapshot.EngineeringStorySnapshot(
                STORY_ID, PROJECT_ID, 115, "OAuth gateway", "IN_PROGRESS",
                "docs/stories/0115-oauth/story.md", null, null, Instant.EPOCH, null);
        var snapshot = new ProjectContextSnapshot(
                new AnalysisContext.ProjectSnapshot(PROJECT_ID, "Project", "project", null,
                        ProjectStatus.ACTIVE), null, List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(story), List.of());

        adapter.buildRepositoryContext(PROJECT_ID, "Prepare Story", snapshot,
                List.of(), STORY_ID);

        ArgumentCaptor<RepositoryRevisionScope> captor =
                ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService, times(1)).build(
                any(), any(), any(), anyList(), anyList(), captor.capture());
        assertEquals(revision, captor.getValue().resolvedRevision());
        assertEquals(RepositoryRevisionScope.SOURCE_CURRENT_REVISION,
                captor.getValue().revisionSource());
    }

    private ProjectContextSnapshot storylessSnapshot() {
        return new ProjectContextSnapshot(
                new AnalysisContext.ProjectSnapshot(PROJECT_ID, "Project", "project", null,
                        ProjectStatus.ACTIVE), null, List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of());
    }

    @Test
    void requestedRevisionPinsTheScopeEvenWithoutAStory() {
        UUID sourceId = UUID.fromString("50000000-0000-0000-0000-000000000242");
        String pinned = "d".repeat(40);
        var source = Source.builder().id(sourceId).build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(PROJECT_ID))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, pinned)).thenReturn(
                new SynchronizedWorkspace(sourceId, java.nio.file.Path.of("/tmp/workspace"), pinned));
        when(repositoryContextService.build(
                any(), any(), any(), anyList(), anyList(), any(), eq("question?")))
                .thenReturn(emptyRepositoryContext());

        adapter.buildRepositoryContext(PROJECT_ID, "Question", storylessSnapshot(),
                List.of(), null, "question?", " " + pinned + " ");

        ArgumentCaptor<RepositoryRevisionScope> captor =
                ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService).build(
                any(), any(), any(), anyList(), anyList(), captor.capture(), eq("question?"));
        assertEquals(pinned, captor.getValue().resolvedRevision());
        assertEquals(RepositoryRevisionScope.SOURCE_REQUESTED, captor.getValue().revisionSource());
        verify(analysisRepository, org.mockito.Mockito.never()).findById(any());
    }

    @Test
    void requestedRevisionTakesPriorityOverTheStoryAndBaselineRevisions() {
        String pinned = "e".repeat(40);
        when(workspaceManager.synchronize(any(), eq(pinned))).thenReturn(
                new SynchronizedWorkspace(DEFAULT_SOURCE_ID, java.nio.file.Path.of("/tmp/workspace"), pinned));

        adapter.buildRepositoryContext(PROJECT_ID, "Prepare Story", snapshot(),
                List.of(), STORY_ID, null, pinned);

        verify(workspaceManager).synchronize(any(), eq(pinned));
        verify(workspaceManager, org.mockito.Mockito.never()).synchronize(any(), org.mockito.ArgumentMatchers.isNull());
    }

    @Test
    void aRequestedRevisionThatDoesNotResolveExactlyFailsClosed() {
        String pinned = "f".repeat(40);
        when(workspaceManager.synchronize(any(), eq(pinned))).thenReturn(
                new SynchronizedWorkspace(DEFAULT_SOURCE_ID, java.nio.file.Path.of("/tmp/workspace"), "c".repeat(40)));

        assertThrows(IllegalArgumentException.class, () -> adapter.buildRepositoryContext(
                PROJECT_ID, "Question", storylessSnapshot(), List.of(), null, null, pinned));
        verify(repositoryContextService, org.mockito.Mockito.never())
                .build(any(), any(), any(), anyList(), anyList(), any());
    }

    @Test
    void noRequestedRevisionAndNoStoryKeepsTheUnscopedBehaviour() {
        adapter.buildRepositoryContext(PROJECT_ID, "Question", storylessSnapshot(), List.of(), null, null, null);

        verify(workspaceManager, org.mockito.Mockito.never()).synchronize(any(), any());
    }

    @Test
    void theAnalysisBaselineNeverSelectsTheAnsweredRevision() {  // Story 0325 D1
        adapter.buildRepositoryContext(PROJECT_ID, "Prepare Story", snapshot(), List.of(), STORY_ID);

        ArgumentCaptor<RepositoryRevisionScope> captor =
                ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService).build(
                any(), any(), any(), anyList(), anyList(), captor.capture());
        assertEquals("c".repeat(40), captor.getValue().resolvedRevision());
        assertEquals(RepositoryRevisionScope.SOURCE_CURRENT_REVISION, captor.getValue().revisionSource());
        verify(analysisRepository, org.mockito.Mockito.never()).findById(any());
    }

    @Test
    void anUnreachableSourceFailsWithoutFallingBackToAnOlderRevision() {  // Story 0325 D3
        var failure = new IllegalStateException("fetch failed");
        when(workspaceManager.synchronize(any(), org.mockito.ArgumentMatchers.isNull())).thenThrow(failure);

        assertEquals(failure, assertThrows(IllegalStateException.class,
                () -> adapter.buildRepositoryContext(
                        PROJECT_ID, "Prepare Story", snapshot(), List.of(), STORY_ID)));
        org.mockito.Mockito.verifyNoInteractions(repositoryContextService);
    }

    @Test
    void absentRequestedFilesAreCarriedByTheRevisionScope(  // Story 0325 D2
            @org.junit.jupiter.api.io.TempDir java.nio.file.Path temp) throws java.io.IOException {
        java.nio.file.Path root = java.nio.file.Files.createDirectory(temp.resolve("repository"));
        java.nio.file.Path outside = java.nio.file.Files.createDirectory(temp.resolve("outside"));
        java.nio.file.Files.writeString(outside.resolve("secret.txt"), "x");
        java.nio.file.Files.createDirectories(root.resolve("docs"));
        java.nio.file.Files.createDirectories(root.resolve(".git"));
        java.nio.file.Files.writeString(root.resolve(".git/config"), "x");
        java.nio.file.Files.writeString(root.resolve("docs/present.md"), "x");
        java.nio.file.Files.createSymbolicLink(root.resolve("link"), outside);
        when(workspaceManager.synchronize(any(), org.mockito.ArgumentMatchers.isNull())).thenReturn(
                new SynchronizedWorkspace(DEFAULT_SOURCE_ID, root, "c".repeat(40)));
        List<String> files = new ArrayList<>(List.of(
                "docs/present.md", "docs", "link", "docs/absent.md", "../outside/secret.txt",
                "link/secret.txt", ".git/config", "docs/absent.md"));
        for (int index = 0; index < 12; index++) files.add("docs/more-" + index + ".md");

        adapter.buildRepositoryContext(PROJECT_ID, "Question", storylessSnapshot(),
                files, null, "question?");

        ArgumentCaptor<RepositoryRevisionScope> captor =
                ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService).build(
                any(), any(), any(), anyList(), anyList(), captor.capture(), eq("question?"));
        List<String> expected = new ArrayList<>(List.of(
                "docs/absent.md", "../outside/secret.txt", "link/secret.txt", ".git/config"));
        for (int index = 0; index < 12; index++) expected.add("docs/more-" + index + ".md");
        assertEquals(expected, captor.getValue().missingRequestedFiles());
    }

    @Test
    void aPinnedRevisionAlsoReportsAbsentAndUnreadablePaths() {  // Story 0325 D2
        String pinned = "d".repeat(40);
        when(workspaceManager.synchronize(any(), eq(pinned))).thenReturn(new SynchronizedWorkspace(
                DEFAULT_SOURCE_ID, java.nio.file.Path.of("/tmp/workspace-0325-none"), pinned));

        adapter.buildRepositoryContext(PROJECT_ID, "Question", storylessSnapshot(),
                List.of("docs/absent.md", "bad\0path"), null, "question?", pinned);

        ArgumentCaptor<RepositoryRevisionScope> captor =
                ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService).build(
                any(), any(), any(), anyList(), anyList(), captor.capture(), eq("question?"));
        assertEquals(List.of("docs/absent.md", "bad\0path"), captor.getValue().missingRequestedFiles());
    }

    @Test
    void aWorkspaceThatMovedIsNotReadForPresence(  // Story 0325 D2
            @org.junit.jupiter.api.io.TempDir java.nio.file.Path root) throws java.io.IOException {
        java.nio.file.Files.createDirectories(root.resolve(".git"));
        java.nio.file.Files.writeString(root.resolve(".git/HEAD"), "e".repeat(40));
        when(workspaceManager.synchronize(any(), org.mockito.ArgumentMatchers.isNull())).thenReturn(
                new SynchronizedWorkspace(DEFAULT_SOURCE_ID, root, "c".repeat(40),
                        new java.util.concurrent.locks.ReentrantLock()));

        assertThrows(com.hopeful117.devlogai.projectfreshness.SourceRevisionUnavailableException.class,
                () -> adapter.buildRepositoryContext(PROJECT_ID, "Question", storylessSnapshot(),
                        List.of("docs/a.md"), null, "question?"));
    }

    @Test
    void storyContextFailsWithTypedErrorWhenNoSourceIsAvailable() {
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(PROJECT_ID))
                .thenReturn(List.of());

        SourceSelectionException exception = assertThrows(SourceSelectionException.class,
                () -> adapter.buildRepositoryContext(PROJECT_ID, "Prepare Story", snapshot(),
                        List.of(), STORY_ID));

        assertEquals(SourceSelectionException.Reason.SOURCE_UNAVAILABLE, exception.reason());
    }

    @Test
    void storyContextFailsWithTypedErrorWhenSourcesAreAmbiguous() {
        var first = Source.builder().id(UUID.fromString(
                "50000000-0000-0000-0000-000000000117")).build();
        var second = Source.builder().id(UUID.fromString(
                "50000000-0000-0000-0000-000000000118")).build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(PROJECT_ID))
                .thenReturn(List.of(first, second));

        SourceSelectionException exception = assertThrows(SourceSelectionException.class,
                () -> adapter.buildRepositoryContext(PROJECT_ID, "Prepare Story", snapshot(),
                        List.of(), STORY_ID));

        assertEquals(SourceSelectionException.Reason.AMBIGUOUS_SOURCE, exception.reason());
    }

    @Test
    void selectedStoryRelevantObservationRetainsSupportFromSameBaseline() {
        Fact support = fact(30, "unmatched support", "collector", "src/support.java",
                Instant.parse("2025-01-01T00:00:00Z"));
        Observation relevant = observation(31, "OAuth gateway boundary", support);
        when(factRepository.findByAnalysisIdOrderByDetectedAtDescIdDesc(any(), any()))
                .thenReturn(List.of(support));
        when(observationRepository.findByAnalysisIdOrderByCreatedAtDescIdDesc(any(), any()))
                .thenReturn(List.of(relevant));

        adapter.buildRepositoryContext(PROJECT_ID, "engineering-story-context-analysis",
                snapshot(), List.of(), STORY_ID);

        AnalysisContext selectedContext = capturedContext();
        assertEquals(List.of(relevant.getId()), selectedContext.observations().stream()
                .map(AnalysisContext.ObservationSnapshot::id).toList());
        assertEquals(List.of(support.getId()), selectedContext.facts().stream()
                .map(AnalysisContext.FactSnapshot::id).toList());
        assertTrue(selectedContext.observations().stream()
                .flatMap(observation -> observation.supportingFactIds().stream())
                .allMatch(id -> selectedContext.facts().stream()
                        .anyMatch(fact -> fact.id().equals(id))));
    }

    @Test
    void requestedFilePathIndependentlyRaisesFactRelevance() {
        Fact newer = fact(32, "engineering generic", "collector", "docs/generic.md",
                Instant.parse("2026-01-01T00:00:00Z"));
        Fact olderFileMatch = fact(33, "engineering generic", "collector",
                "backend/payments/LedgerWriter.java",
                Instant.parse("2025-01-01T00:00:00Z"));
        when(factRepository.findByAnalysisIdOrderByDetectedAtDescIdDesc(any(), any()))
                .thenReturn(List.of(newer, olderFileMatch));
        when(observationRepository.findByAnalysisIdOrderByCreatedAtDescIdDesc(any(), any()))
                .thenReturn(List.of());

        adapter.buildRepositoryContext(PROJECT_ID, "engineering-story-context-analysis",
                snapshot(), List.of("backend/payments/LedgerWriter.java"), STORY_ID);

        AnalysisContext selectedContext = capturedContext();
        assertEquals(olderFileMatch.getId(), selectedContext.facts().getFirst().id());
    }

    @Test
    void noStoryOrIntentMatchProducesEmptyKnowledgeInsteadOfRecentFallback() {
        when(factRepository.findByAnalysisIdOrderByDetectedAtDescIdDesc(any(), any()))
                .thenReturn(List.of(fact(40, "banana", "collector", "fruit.txt", Instant.EPOCH)));
        when(observationRepository.findByAnalysisIdOrderByCreatedAtDescIdDesc(any(), any()))
                .thenReturn(List.of(observation(41, "orange", null)));

        adapter.buildRepositoryContext(PROJECT_ID, "architecture analysis",
                snapshot(), List.of(), STORY_ID);

        AnalysisContext selectedContext = capturedContext();
        assertTrue(selectedContext.facts().isEmpty());
        assertTrue(selectedContext.observations().isEmpty());
    }

    private AnalysisContext capturedContext() {
        ArgumentCaptor<AnalysisContext> captor = ArgumentCaptor.forClass(AnalysisContext.class);
        verify(repositoryContextService).build(captor.capture(), any(), any(), anyList(),
                anyList(), any());
        return captor.getValue();
    }

    private ProjectContextSnapshot snapshot() {
        var project = new AnalysisContext.ProjectSnapshot(
                PROJECT_ID, "Project", "project", null, ProjectStatus.ACTIVE);
        var profile = new ProjectProfileResponse(
                UUID.fromString("40000000-0000-0000-0000-000000000115"), PROJECT_ID,
                ANALYSIS_ID, "v1", "revision", Instant.EPOCH, null, Map.of(),
                new ProjectProfileResponse.Completeness(ProfileCompletenessStatus.COMPLETE,
                        true, false, 0, 0, 1, 0, 0),
                List.of(), null, List.of(), 1);
        var story = new ProjectContextSnapshot.EngineeringStorySnapshot(
                STORY_ID, PROJECT_ID, 115, "OAuth gateway", "IN_PROGRESS",
                "docs/stories/0115-oauth/story.md", null, null, Instant.EPOCH, null);
        return new ProjectContextSnapshot(project, profile,
                List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(story), List.of());
    }

    private Fact fact(
            long id,
            String content,
            String source,
            String evidenceReference,
            Instant detectedAt
    ) {
        return Fact.builder()
                .id(new UUID(0, id))
                .type(FactType.OTHER)
                .content(content)
                .source(source)
                .evidenceReferences(new LinkedHashSet<>(List.of(evidenceReference)))
                .detectedAt(detectedAt)
                .build();
    }

    private Observation observation(long id, String content, Fact supportingFact) {
        LinkedHashSet<Fact> supportingFacts = supportingFact == null
                ? new LinkedHashSet<>() : new LinkedHashSet<>(List.of(supportingFact));
        return Observation.builder()
                .id(new UUID(0, id))
                .type(ObservationType.OTHER)
                .content(content)
                .ruleId("rule")
                .ruleVersion("v1")
                .supportingFacts(supportingFacts)
                .createdAt(Instant.ofEpochSecond(id))
                .build();
    }

    private RepositoryContext emptyRepositoryContext() {
        return new RepositoryContext(
                "repository-context-engine-v1", ContextProfile.ENGINEERING_STORY,
                List.of("engineering-story-v1"), "context-intelligence-v1", List.of(),
                List.of(), Map.of(), new RepositoryContext.ContextBudget(60, 500, 20, 6000),
                0, 0, 0, false, List.of(), List.of(), "b".repeat(64));
    }
}
