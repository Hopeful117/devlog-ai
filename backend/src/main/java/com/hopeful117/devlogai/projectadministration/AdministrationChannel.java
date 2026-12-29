package com.hopeful117.devlogai.projectadministration;

/** Where the confirmation was given. Stored as text in V116. */
public enum AdministrationChannel {
    /** Confirmed in a dialog of the MCP client: no person was verified (ADR-095 D1). */
    CLIENT_CONFIRMED,
    /** Typed on the installation's own machine (ADR-095 D3). */
    SHELL,
    /** The signed-in human owner. */
    WEB
}
