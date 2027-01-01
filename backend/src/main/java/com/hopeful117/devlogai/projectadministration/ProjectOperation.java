package com.hopeful117.devlogai.projectadministration;

/** What can be done to an existing project (ADR-095, ADR-096 D3). Stored as text in V116, V117 and V119. */
public enum ProjectOperation {
    FOLLOW_SOURCE, UNFOLLOW_SOURCE, SET_DOCUMENT_ROOTS, ARCHIVE, REACTIVATE, DELETE, OPEN_TO_AGENT, CLOSE_TO_AGENT;

    /** The agent never widens its own access: only the operator, in the shell. */
    public boolean operatorOnly() {
        return this == OPEN_TO_AGENT || this == CLOSE_TO_AGENT;
    }

    public boolean concernsSource() {
        return this == FOLLOW_SOURCE || this == UNFOLLOW_SOURCE || this == SET_DOCUMENT_ROOTS;
    }
}
