package com.hopeful117.devlogai.repositoryobservation;

import com.hopeful117.devlogai.RecoverySafeSchedulingConfiguration;
import com.hopeful117.devlogai.projectfreshness.ProjectFreshnessService;
import com.hopeful117.devlogai.repositorysync.RepositorySyncJobRepository;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.scheduling.annotation.ScheduledAnnotationBeanPostProcessor;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

/**
 * Kill-switch contract (mission §36): when automatic observation is disabled,
 * no scheduling infrastructure may exist in the context at all.
 */
class RepositoryObservationConfigurationTest {

    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withUserConfiguration(RepositoryObservationConfiguration.class);

    @Test
    void enablesSchedulingOnlyWhenObservationIsEnabled() {
        runner.withPropertyValues("devlog.repository-observation.enabled=true")
                .run(context -> assertThat(context)
                        .hasSingleBean(ScheduledAnnotationBeanPostProcessor.class));
    }

    @Test
    void introducesNoSchedulingWhenDisabled() {
        runner.withPropertyValues("devlog.repository-observation.enabled=false")
                .run(context -> assertThat(context)
                        .doesNotHaveBean(ScheduledAnnotationBeanPostProcessor.class));
    }

    @Test
    void introducesNoSchedulingWhenUnconfigured() {
        runner.run(context -> assertThat(context)
                .doesNotHaveBean(ScheduledAnnotationBeanPostProcessor.class));
    }

    /** Core enables scheduling elsewhere too, so the switch must remove the detector itself. */
    @Test
    void removesTheDetectorWhenDisabledEvenIfSchedulingIsEnabledElsewhere() {
        ApplicationContextRunner core = new ApplicationContextRunner()
                .withUserConfiguration(
                        RecoverySafeSchedulingConfiguration.class,
                        RepositoryObservationConfiguration.class,
                        ScheduledRepositoryChangeDetector.class)
                .withBean(SourceRepository.class, () -> mock(SourceRepository.class))
                .withBean(ProjectFreshnessService.class, () -> mock(ProjectFreshnessService.class))
                .withBean(RepositoryRevisionProbe.class, () -> mock(RepositoryRevisionProbe.class))
                .withBean(RepositorySyncJobRepository.class, () -> mock(RepositorySyncJobRepository.class));

        core.withPropertyValues("devlog.repository-observation.enabled=false")
                .run(context -> assertThat(context)
                        .hasSingleBean(ScheduledAnnotationBeanPostProcessor.class)
                        .doesNotHaveBean(ScheduledRepositoryChangeDetector.class));
        core.withPropertyValues("devlog.repository-observation.enabled=true")
                .run(context -> assertThat(context).hasSingleBean(ScheduledRepositoryChangeDetector.class));
    }
}
