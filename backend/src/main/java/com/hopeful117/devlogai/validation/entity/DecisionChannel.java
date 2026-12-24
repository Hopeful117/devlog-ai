package com.hopeful117.devlogai.validation.entity;

/** How a decision reached Core, and so what is known about who took it (ADR-094 D6). */
public enum DecisionChannel {
    /** Taken by the authenticated human project owner in the DevLog web interface. */
    WEB,
    /**
     * Submitted by the configured agent, with a confirmation received from the MCP client. The recorded
     * principal is the agent: no person is verified as the reviewer.
     */
    CLIENT_CONFIRMED,
    /** Recorded before ADR-094: the reviewer identifier was chosen by the caller and never verified. */
    LEGACY
}
