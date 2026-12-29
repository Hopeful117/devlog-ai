package com.hopeful117.devlogai.repositoryobservation;

import com.hopeful117.devlogai.RecoverySafeSchedulingConfiguration;
import com.hopeful117.devlogai.followup.RepositoryObservationFailures;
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
 * the detector does not exist.
 */
class RepositoryObservationConfigurationTest {

    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withUserConfiguration(RepositoryObservationConfiguration.class);

    /** Story 0319: otherwise recovery-safe mode would let every scheduled task run. */
    @Test
    void neverEnablesSchedulingByItself() {
        for (String enabled : new String[]{"true", "false"}) {
            runner.withPropertyValues("devlog.repository-observation.enabled=" + enabled)
                    .run(context -> assertThat(context)
                            .doesNotHaveBean(ScheduledAnnotationBeanPostProcessor.class));
        }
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
                .withBean(RepositorySyncJobRepository.class, () -> mock(RepositorySyncJobRepository.class))
                .withBean(RepositoryObservationFailures.class, () -> mock(RepositoryObservationFailures.class))
                .withBean(java.time.Clock.class, java.time.Clock::systemUTC);

        core.withPropertyValues("devlog.repository-observation.enabled=false")
                .run(context -> assertThat(context)
                        .hasSingleBean(ScheduledAnnotationBeanPostProcessor.class)
                        .doesNotHaveBean(ScheduledRepositoryChangeDetector.class));
        core.withPropertyValues("devlog.repository-observation.enabled=true")
                .run(context -> assertThat(context).hasSingleBean(ScheduledRepositoryChangeDetector.class));
    }
}
