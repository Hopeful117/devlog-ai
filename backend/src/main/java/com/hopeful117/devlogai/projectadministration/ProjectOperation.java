package com.hopeful117.devlogai.projectadministration;

/** What the owner can do to an existing project (ADR-095). Stored as text in V116. */
public enum ProjectOperation {
    FOLLOW_SOURCE, UNFOLLOW_SOURCE, ARCHIVE, REACTIVATE, DELETE;

    public boolean concernsSource() {
        return this == FOLLOW_SOURCE || this == UNFOLLOW_SOURCE;
    }
}
