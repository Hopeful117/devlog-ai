package com.hopeful117.devlogai;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import com.hopeful117.devlogai.repositoryobservation.RepositoryObservationConfiguration;
import org.springframework.scheduling.annotation.ScheduledAnnotationBeanPostProcessor;

import static org.assertj.core.api.Assertions.assertThat;

class RecoverySafeSchedulingConfigurationTest {

    private final ApplicationContextRunner contextRunner = new ApplicationContextRunner()
            .withUserConfiguration(RecoverySafeSchedulingConfiguration.class);

    @Test
    void enablesSchedulingByDefaultForExistingInstallations() {
        contextRunner.run(context ->
                assertThat(context).hasSingleBean(ScheduledAnnotationBeanPostProcessor.class));
    }

    @Test
    void disablesScheduledWorkInRecoverySafeMode() {
        contextRunner
                .withPropertyValues("devlog.recovery.safe-mode=true")
                .run(context ->
                        assertThat(context).doesNotHaveBean(ScheduledAnnotationBeanPostProcessor.class));
    }

    @Test
    void recoveryModeAlsoRequiresRepositoryObservationSchedulingToBeDisabled() {
        new ApplicationContextRunner()
                .withUserConfiguration(
                        RecoverySafeSchedulingConfiguration.class,
                        RepositoryObservationConfiguration.class)
                .withPropertyValues(
                        "devlog.recovery.safe-mode=true",
                        "devlog.repository-observation.enabled=false")
                .run(context ->
                        assertThat(context).doesNotHaveBean(ScheduledAnnotationBeanPostProcessor.class));
    }
}
