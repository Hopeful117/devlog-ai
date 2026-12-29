package com.hopeful117.devlogai.projectfreshness;

/** What is late compared with the repository (Story 0320). A closed list, shown to agents and people. */
public enum FreshnessDelay {
    /** The recorded repository head cannot be trusted: observing fails, or an answer has read another head. */
    OBSERVATION,
    IMPORT,
    ANALYSIS,
    ADR_INDEX
}
