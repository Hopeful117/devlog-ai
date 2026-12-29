package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0322, criterion 7: a waiting import neither runs nor is lost while its project is archived. */
class RepositorySyncJobClaimTest {
    private final RepositorySyncJobRepository jobs = mock(RepositorySyncJobRepository.class);
    private final SourceRepository sources = mock(SourceRepository.class);
    private final RepositorySyncJobStateService state =
            new RepositorySyncJobStateService(jobs, sources, Clock.systemUTC());

    @Test
    void aWaitingImportStaysWaitingUntilTheProjectIsReactivated() {
        UUID id = UUID.randomUUID();
        Project project = Project.builder().id(UUID.randomUUID()).status(ProjectStatus.ARCHIVED).build();
        Source source = Source.builder().id(UUID.randomUUID()).active(true).project(project).build();
        RepositorySyncJob job = new RepositorySyncJob();
        job.setProject(project);
        job.setSource(source);
        job.setStatus(RepositorySyncJob.SyncStatus.PENDING);
        when(jobs.findById(id)).thenReturn(Optional.of(job));
        when(sources.findWithProjectById(source.getId())).thenReturn(Optional.of(source));

        assertThat(state.claim(id)).isNull();
        assertThat(job.getStatus()).isEqualTo(RepositorySyncJob.SyncStatus.PENDING);

        project.setStatus(ProjectStatus.ACTIVE);
        assertThat(state.claim(id)).isNotNull();
        assertThat(job.getStatus()).isEqualTo(RepositorySyncJob.SyncStatus.RUNNING);
    }
}
