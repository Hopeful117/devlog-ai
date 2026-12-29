package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.projectcontext.projection.AgentContextProjectionService;
import com.hopeful117.devlogai.projectcontext.projection.AgentEngineeringStoryContext;
import com.hopeful117.devlogai.projectcontext.projection.AgentRepositoryContext;
import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessSummary;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class EngineeringStoryContextServiceTest {

    @Mock
    ProjectContextProvider projectContextProvider;

    @Mock
    RepositoryContextAdapter repositoryContextAdapter;

    @Mock
    AgentContextProjectionService projectionService;

    @Mock
    ProjectFreshnessService freshnessService;

    @InjectMocks
    EngineeringStoryContextServiceImpl service;

    @Test
    void shouldBuildEngineeringStoryContext() {
        UUID projectId = UUID.randomUUID();
        ProjectContextSnapshot snapshot = mock(ProjectContextSnapshot.class);

        when(projectContextProvider.build(projectId)).thenReturn(snapshot);

        EngineeringStoryContext context = service.build(projectId);

        assertNotNull(context);
        assertEquals(projectId, context.projectId());
        assertEquals(snapshot, context.projectContext());
        assertNotNull(context.generatedAt());
        verify(projectContextProvider).build(projectId);
    }

    @Test
    void shouldPropagateExceptionWhenProjectNotFound() {
        UUID projectId = UUID.randomUUID();

        when(projectContextProvider.build(projectId))
                .thenThrow(new EntityNotFoundException("Project", projectId));

        assertThrows(EntityNotFoundException.class, () -> service.build(projectId));
        verify(projectContextProvider).build(projectId);
    }

    @Test
    void shouldBuildWithRepositoryContext() {
        UUID projectId = UUID.randomUUID();
        String description = "Add authentication module";
        ProjectContextSnapshot snapshot = mock(ProjectContextSnapshot.class);
        RepositoryContext repositoryContext = mock(RepositoryContext.class);

        when(freshnessService.summary(projectId)).thenReturn(new ProjectFreshnessSummary(
                "v1", projectId, java.util.List.of(), 0, false));
        when(projectContextProvider.build(projectId)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(
                projectId, description, snapshot))
                .thenReturn(repositoryContext);

        EngineeringStoryContext context =
                service.buildWithRepositoryContext(projectId, description);

        assertNotNull(context);
        assertEquals(projectId, context.projectId());
        assertEquals(snapshot, context.projectContext());
        assertEquals(repositoryContext, context.repositoryContext());
        assertNotNull(context.generatedAt());
        verify(projectContextProvider).build(projectId);
        verify(repositoryContextAdapter)
                .buildRepositoryContext(projectId, description, snapshot);
    }

    @Test
    void shouldBuildAgentContextFromOneProjectSnapshot() {
        UUID projectId = UUID.randomUUID();
        String description = "Compact context";
        ProjectContextSnapshot snapshot = mock(ProjectContextSnapshot.class);
        RepositoryContext repositoryContext = mock(RepositoryContext.class);
        AgentEngineeringStoryContext projected = mock(AgentEngineeringStoryContext.class);
        AgentRepositoryContext projectedRepository = mock(AgentRepositoryContext.class);
        AgentRepositoryContext.Accounting accounting =
                mock(AgentRepositoryContext.Accounting.class);

        when(freshnessService.summary(projectId)).thenReturn(new ProjectFreshnessSummary(
                "v1", projectId, java.util.List.of(), 0, false));
        when(projectContextProvider.build(projectId)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(
                projectId, description, snapshot)).thenReturn(repositoryContext);
        when(projectionService.project(any(), any(), any(), any(), any()))
                .thenReturn(projected);
        when(projected.repositoryContext()).thenReturn(projectedRepository);
        when(projectedRepository.evidence()).thenReturn(java.util.List.of());
        when(projectedRepository.accounting()).thenReturn(accounting);

        assertSame(projected,
                service.buildAgentWithRepositoryContext(projectId, description));

        verify(projectContextProvider, times(1)).build(projectId);
        verify(repositoryContextAdapter).buildRepositoryContext(
                projectId, description, snapshot);
    }

    @Test
    void shouldBuildRepositoryContextWhenLatestProjectProfileIsNull() {
        UUID projectId = UUID.randomUUID();
        String description = "Context without profile";
        ProjectContextSnapshot snapshot = new ProjectContextSnapshot(
                new AnalysisContext.ProjectSnapshot(
                        projectId, "Engineering-Skills", "engineering-skills",
                        "Workflow repository", null),
                null,
                java.util.List.of(),
                java.util.List.of(),
                java.util.List.of(),
                java.util.List.of(),
                java.util.List.of(),
                java.util.List.of()
        );
        RepositoryContext repositoryContext = mock(RepositoryContext.class);

        when(freshnessService.summary(projectId)).thenReturn(new ProjectFreshnessSummary(
                "v1", projectId, java.util.List.of(), 0, false));
        when(projectContextProvider.build(projectId)).thenReturn(snapshot);
        when(repositoryContextAdapter.buildRepositoryContext(
                projectId, description, snapshot))
                .thenReturn(repositoryContext);

        EngineeringStoryContext context =
                service.buildWithRepositoryContext(projectId, description);

        assertNotNull(context);
        assertNull(context.projectContext().latestProjectProfile());
        assertEquals(repositoryContext, context.repositoryContext());
    }
}
