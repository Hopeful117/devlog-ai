package com.hopeful117.devlogai.repositorysync;

/** What an import did to the revision that DevLog is known to represent (Story 0318). */
public enum CheckpointOutcome {
    /** DevLog now represents the imported revision. */
    ADVANCED,
    /** It already represented this revision, or a newer one. */
    UNCHANGED,
    /** A revision was named, so the import does not count as catching up. */
    NOT_APPLICABLE,
    /** History was rewritten: the commits are stored and the checkpoint is kept. */
    DIVERGED,
    /** The commits are stored but the checkpoint could not be written. Importing again is safe. */
    FAILED
}
