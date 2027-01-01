package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.engineeringcontext.EngineeringContextFacade;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.repositorycontext.RequestedFilesOnly;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0328: agent preparation builds its context with unrequested file text left out. */
class StoryContextPreparationScopeTest {

    @Test
    void buildsTheCanonicalContextForRequestedFilesOnly() {
        ProjectRepository projects = mock(ProjectRepository.class);
        when(projects.findBySlug("demo")).thenReturn(Optional.of(mock(Project.class)));
        AtomicBoolean marked = new AtomicBoolean();
        EngineeringContextFacade facade = mock(EngineeringContextFacade.class, invocation -> {
            marked.set(RequestedFilesOnly.active());
            return null;
        });
        var service = new StoryContextPreparationService(
                projects, mock(EngineeringStoryRepository.class), facade, new ObjectMapper());

        assertThrows(IllegalStateException.class,
                () -> service.prepare("demo", null, "intent", List.of("docs/story.md"), "question"));

        assertTrue(marked.get());
        assertFalse(RequestedFilesOnly.active());
    }
}
