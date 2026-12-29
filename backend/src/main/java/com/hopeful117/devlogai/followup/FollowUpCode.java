package com.hopeful117.devlogai.followup;

/** Closed list of reasons shown for a step that is not up to date (Story 0319). Never holds raw error text. */
public enum FollowUpCode {
    SOURCE_UNREACHABLE,
    WORKSPACE_PERMISSION,
    REVISION_MISSING,
    HISTORY_DIVERGED(true),
    GIT_TIMEOUT,
    EMBEDDING_FAILED,
    INDEX_BUDGET_EXCEEDED(true),
    CONTENT_BLOCKED(true),
    INTERNAL,

    /** Not failures: the step waits or was never started. */
    EMBEDDING_QUOTA_SUSPENDED,
    EMBEDDING_NOT_CONFIGURED,
    IMPORT_NEEDED,
    INDEX_NOT_STARTED;

    private final boolean lasting;

    FollowUpCode() {
        this(false);
    }

    FollowUpCode(boolean lasting) {
        this.lasting = lasting;
    }

    /** A lasting failure is never retried on the same revision. */
    public boolean lasting() {
        return lasting;
    }
}
