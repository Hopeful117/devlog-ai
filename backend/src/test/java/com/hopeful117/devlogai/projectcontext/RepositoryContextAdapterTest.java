package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.insight.entity.Insight;
import com.hopeful117.devlogai.insight.entity.InsightStatus;
import com.hopeful117.devlogai.insight.repository.InsightRepository;
import com.hopeful117.devlogai.knowledge.relation.entity.EntityType;
import com.hopeful117.devlogai.knowledge.relation.entity.KnowledgeRelationType;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextService;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.Instant;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.mockito.ArgumentMatchers.any;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class RepositoryContextAdapterTest {

    @Mock
    ProjectContextProvider projectContextProvider;

    @Mock
    RepositoryContextService repositoryContextService;

    @Mock
    InsightRepository insightRepository;

    @Mock
    SourceRepository sourceRepository;

    @Mock
    WorkspaceManager workspaceManager;

    @InjectMocks
    RepositoryContextAdapter adapter;

    private ProjectContextSnapshot snapshot(UUID projectId) {
        AnalysisContext.ProjectSnapshot project =
                new AnalysisContext.ProjectSnapshot(
                        projectId, "Test Project", "test-project",
                        null, ProjectStatus.ACTIVE);
        return new ProjectContextSnapshot(
                project, null, List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of());
    }

    private ProjectContextSnapshot snapshotWithKnowledge(UUID projectId) {
        AnalysisContext.ProjectSnapshot project =
                new AnalysisContext.ProjectSnapshot(
                        projectId, "Test Project", "test-project",
                        null, ProjectStatus.ACTIVE);

        ProjectContextSnapshot.EngineeringEventSnapshot event =
                new ProjectContextSnapshot.EngineeringEventSnapshot(
                        UUID.randomUUID(), "FEATURE_INTRODUCTION", "Added auth",
                        "Authentication module", UUID.randomUUID(),
                        "abc123", "def456", Instant.now(), UUID.randomUUID());

        ProjectContextSnapshot.ChallengeSnapshot challenge =
                new ProjectContextSnapshot.ChallengeSnapshot(
                        UUID.randomUUID(), "Performance", "Slow queries",
                        "High", "OPEN", null, Instant.now());

        ProjectContextSnapshot.KnowledgeRelationSnapshot relation =
                new ProjectContextSnapshot.KnowledgeRelationSnapshot(
                        UUID.randomUUID(), EntityType.CHALLENGE, UUID.randomUUID(),
                        EntityType.DECISION, UUID.randomUUID(),
                        KnowledgeRelationType.INFORMED_BY, "Performance informed decision",
                        Instant.now());

        return new ProjectContextSnapshot(
                project, null, List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(),
                List.of(event), List.of(challenge), List.of(relation), List.of());
    }

    @Test
    void shouldBuildRepositoryContextWithStoryDescription() {
        UUID projectId = UUID.randomUUID();
        String description = "Add authentication module";
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        RepositoryContext result =
                adapter.buildRepositoryContext(projectId, description);

        assertNotNull(result);
        assertEquals(expected, result);

        ArgumentCaptor<AnalysisContext> contextCaptor =
                ArgumentCaptor.forClass(AnalysisContext.class);
        verify(repositoryContextService).build(
                contextCaptor.capture(), any(), any(), any());

        AnalysisContext ctx = contextCaptor.getValue();
        assertEquals(projectId, ctx.project().id());
        assertEquals("engineering-story-preparation",
                ctx.analysis().intentId());
        assertEquals("v1", ctx.analysis().intentVersion());
    }

    @Test
    void questionIsPassedSeparatelyAndNotSmuggledThroughGuidance() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "a".repeat(40);
        Source source = Source.builder().id(sourceId).build();
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE))).thenReturn(List.of());
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null)).thenReturn(
                new SynchronizedWorkspace(sourceId, Path.of("/tmp/question-workspace"), revision));

        adapter.buildRepositoryContext(projectId, "Prepare the story", snapshot(projectId),
                List.of("backend/src/Main.java"), null, "Which component owns polling?");

        ArgumentCaptor<UserGuidance> guidanceCaptor = ArgumentCaptor.forClass(UserGuidance.class);
        ArgumentCaptor<String> questionCaptor = ArgumentCaptor.forClass(String.class);
        verify(repositoryContextService).build(any(), any(), guidanceCaptor.capture(), any(),
                anyList(), any(), questionCaptor.capture());
        assertEquals("Which component owns polling?", questionCaptor.getValue());
        assertEquals("Prepare the story backend/src/Main.java",
                guidanceCaptor.getValue().focus());
    }

    @Test
    void scopeNamesTheRequestedStoryOnlyWhenOneIsRequested() {  // Story 0274 D1
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        UUID storyId = UUID.randomUUID();
        String revision = "a".repeat(40);
        Source source = Source.builder().id(sourceId).build();
        ProjectContextSnapshot.EngineeringStorySnapshot story = new ProjectContextSnapshot.EngineeringStorySnapshot(
                storyId, projectId, 274, "Budget", "IN_PROGRESS",
                "docs/stories/0274-x/story.md", null, null, Instant.EPOCH, null);
        ProjectContextSnapshot base = snapshot(projectId);
        ProjectContextSnapshot withStory = new ProjectContextSnapshot(
                base.project(), null, List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of(story));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE))).thenReturn(List.of());
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(eq(source), any())).thenReturn(
                new SynchronizedWorkspace(sourceId, Path.of("/tmp/question-workspace"), revision));
        when(repositoryContextService.build(any(), any(), any(), any(), anyList(), any(), any()))
                .thenReturn(null);

        adapter.buildRepositoryContext(projectId, "Prepare", withStory, List.of(), null, "Which ADR?");
        ArgumentCaptor<RepositoryRevisionScope> unscoped = ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService).build(any(), any(), any(), any(), anyList(), unscoped.capture(), any());
        assertNull(unscoped.getValue().storyId());

        try {
            adapter.buildRepositoryContext(projectId, "Prepare", withStory, List.of(), storyId, "Which ADR?");
        } catch (NullPointerException ignored) {
            // Story filtering of the stubbed null context is outside this test; the scope is captured first.
        }
        ArgumentCaptor<RepositoryRevisionScope> scoped = ArgumentCaptor.forClass(RepositoryRevisionScope.class);
        verify(repositoryContextService, org.mockito.Mockito.times(2))
                .build(any(), any(), any(), any(), anyList(), scoped.capture(), any());
        assertEquals(storyId, scoped.getAllValues().get(1).storyId());
    }

    @Test
    void queryUnderstandingUsesOriginalAndEnrichedGuidanceWithoutChangingBoundedMaterialization() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE))).thenReturn(List.of());
        when(repositoryContextService.buildQueryUnderstanding(
                any(), any(), any(), any(), any(), any(), anyList(), isNull()))
                .thenReturn(expected);

        RepositoryContext result = adapter.buildRepositoryContext(
                projectId, "Prepare the story", snapshot(projectId),
                List.of("README.md"), null, "Where is authorization enforced?",
                List.of("credential binding", "authorization boundary"));

        assertEquals(expected, result);
        ArgumentCaptor<UserGuidance> guidance = ArgumentCaptor.forClass(UserGuidance.class);
        verify(repositoryContextService).buildQueryUnderstanding(
                any(), any(), guidance.capture(), any(), any(), any(), anyList(), isNull());
        assertEquals("Prepare the story Where is authorization enforced? README.md",
                guidance.getValue().focus());
    }

    @Test
    void emptyQueryUnderstandingResultContinuesWithTheOriginalQuestionSearch() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String originalQuestion = "Where is authorization enforced?";
        Source source = Source.builder().id(sourceId).build();
        RepositoryContext expected = mock(RepositoryContext.class);
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE))).thenReturn(List.of());
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null)).thenReturn(
                new SynchronizedWorkspace(sourceId, Path.of("/tmp/original-query-workspace"),
                        "b".repeat(40)));
        when(repositoryContextService.build(
                any(), any(), any(), any(), anyList(), any(), eq(originalQuestion)))
                .thenReturn(expected);

        RepositoryContext result = adapter.buildRepositoryContext(
                projectId, "Prepare the story", snapshot(projectId),
                List.of("README.md"), null, originalQuestion, List.of());

        assertEquals(expected, result);
        verify(repositoryContextService).build(
                any(), any(), any(), any(), anyList(), any(), eq(originalQuestion));
        verify(repositoryContextService, never()).buildQueryUnderstanding(
                any(), any(), any(), any(), any(), any(), anyList(), any());
    }

    @Test
    void shouldBuildRepositoryContextWithNullDescription() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), isNull(), any())).thenReturn(expected);

        RepositoryContext result =
                adapter.buildRepositoryContext(projectId, null);

        assertNotNull(result);
        assertEquals(expected, result);
    }

    @Test
    void shouldLoadInsightsByProjectId() {
        UUID projectId = UUID.randomUUID();
        Insight insight1 = mock(Insight.class);
        Insight insight2 = mock(Insight.class);
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of(insight1, insight2));
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test description");

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<Insight>> insightsCaptor =
                ArgumentCaptor.forClass(List.class);
        verify(repositoryContextService).build(
                any(), any(), any(), insightsCaptor.capture());
        assertEquals(2, insightsCaptor.getValue().size());
    }

    @Test
    void shouldPassIntentDefinitionWithEngineeringStoryProfile() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        ArgumentCaptor<com.hopeful117.devlogai.intent.model.IntentDefinition>
                intentCaptor = ArgumentCaptor.forClass(
                com.hopeful117.devlogai.intent.model.IntentDefinition.class);
        verify(repositoryContextService).build(
                any(), intentCaptor.capture(), any(), any());

        com.hopeful117.devlogai.intent.model.IntentDefinition intent =
                intentCaptor.getValue();
        assertEquals("engineering-story-preparation", intent.id());
        assertEquals("v1", intent.version());
        assertEquals(List.of("engineering-story-v1"), intent.contextProfiles());
    }

    @Test
    void shouldPropagateValidatedEngineeringEventsToAnalysisContext() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshotWithKnowledge(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        ArgumentCaptor<AnalysisContext> contextCaptor =
                ArgumentCaptor.forClass(AnalysisContext.class);
        verify(repositoryContextService).build(
                contextCaptor.capture(), any(), any(), any());

        AnalysisContext ctx = contextCaptor.getValue();
        assertEquals(1, ctx.validatedEngineeringEvents().size());
        assertEquals("FEATURE_INTRODUCTION",
                ctx.validatedEngineeringEvents().getFirst().category());
    }

    @Test
    void shouldPropagateOpenChallengesToAnalysisContext() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshotWithKnowledge(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        ArgumentCaptor<AnalysisContext> contextCaptor =
                ArgumentCaptor.forClass(AnalysisContext.class);
        verify(repositoryContextService).build(
                contextCaptor.capture(), any(), any(), any());

        AnalysisContext ctx = contextCaptor.getValue();
        assertEquals(1, ctx.openChallenges().size());
        assertEquals("Performance", ctx.openChallenges().getFirst().title());
        assertEquals("OPEN", ctx.openChallenges().getFirst().status());
    }

    @Test
    void shouldPropagateKnowledgeRelationsToAnalysisContext() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshotWithKnowledge(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        ArgumentCaptor<AnalysisContext> contextCaptor =
                ArgumentCaptor.forClass(AnalysisContext.class);
        verify(repositoryContextService).build(
                contextCaptor.capture(), any(), any(), any());

        AnalysisContext ctx = contextCaptor.getValue();
        assertEquals(1, ctx.knowledgeRelations().size());
        assertEquals(KnowledgeRelationType.INFORMED_BY,
                ctx.knowledgeRelations().getFirst().relationType());
        assertEquals(EntityType.CHALLENGE,
                ctx.knowledgeRelations().getFirst().sourceEntityType());
    }

    @Test
    void shouldForwardActiveInsightsToRepositoryContext() {
        UUID projectId = UUID.randomUUID();
        Insight active = Insight.builder()
                .id(UUID.randomUUID())
                .analysis(com.hopeful117.devlogai.analysis.entity.Analysis.builder().id(UUID.randomUUID()).build())
                .proposal(com.hopeful117.devlogai.proposal.entity.ValidatableProposal.builder().id(UUID.randomUUID()).build())
                .type(com.hopeful117.devlogai.insight.entity.InsightType.ARCHITECTURAL)
                .severity(com.hopeful117.devlogai.insight.entity.InsightSeverity.INFO)
                .title("Active insight")
                .content("Current understanding")
                .status(InsightStatus.ACTIVE)
                .createdAt(Instant.now())
                .build();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of(active));
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<Insight>> insightsCaptor =
                ArgumentCaptor.forClass(List.class);
        verify(repositoryContextService).build(
                any(), any(), any(), insightsCaptor.capture());
        assertEquals(1, insightsCaptor.getValue().size());
        assertEquals(InsightStatus.ACTIVE, insightsCaptor.getValue().getFirst().getStatus());
    }

    @Test
    void shouldForwardEmptyActiveInsightsWithoutFallback() {
        UUID projectId = UUID.randomUUID();
        RepositoryContext expected = mock(RepositoryContext.class);

        when(projectContextProvider.build(projectId))
                .thenReturn(snapshot(projectId));
        when(insightRepository.findByProjectIdAndStatusInOrderByCreatedAtDescIdDesc(
                projectId, List.of(InsightStatus.ACTIVE)))
                .thenReturn(List.of());
        when(repositoryContextService.build(
                any(), any(), any(), any())).thenReturn(expected);

        adapter.buildRepositoryContext(projectId, "Test");

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<Insight>> insightsCaptor =
                ArgumentCaptor.forClass(List.class);
        verify(repositoryContextService).build(
                any(), any(), any(), insightsCaptor.capture());
        assertEquals(0, insightsCaptor.getValue().size());
    }
}
