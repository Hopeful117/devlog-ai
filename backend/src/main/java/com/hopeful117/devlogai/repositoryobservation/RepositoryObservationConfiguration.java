package com.hopeful117.devlogai.repositoryobservation;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

/**
 * Enables automatic repository HEAD change detection (ADR-062). Kill-switch:
 * {@code devlog.repository-observation.enabled=false} removes the scheduled
 * detector entirely. Single-instance deployment is assumed; fixedDelay
 * prevents overlapping cycles within the process. Scheduling itself is enabled by
 * {@code RecoverySafeSchedulingConfiguration}, so recovery-safe mode also stops this detector.
 */
@Configuration
@ConditionalOnProperty(prefix = "devlog.repository-observation",
        name = "enabled", havingValue = "true", matchIfMissing = false)
@EnableConfigurationProperties(RepositoryObservationProperties.class)
public class RepositoryObservationConfiguration {
}
