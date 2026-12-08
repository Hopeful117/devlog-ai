package com.hopeful117.devlogai;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Allows an isolated recovery verification runtime to keep persisted scheduled
 * work inert. Normal installations retain scheduling unless safe mode is
 * explicitly enabled.
 */
@Configuration
@EnableScheduling
@ConditionalOnProperty(
        name = "devlog.recovery.safe-mode",
        havingValue = "false",
        matchIfMissing = true)
public class RecoverySafeSchedulingConfiguration {
}
