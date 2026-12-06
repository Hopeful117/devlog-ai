package com.hopeful117.devlogai.retrieval.service;

public enum IndexingResult {
    INDEXED,
    SKIPPED,
    EMBEDDING_FAILED,
    STALE,
    /** Story 0270 A2: the project-wide channel is disabled; nothing was read or sent. */
    DISABLED,
    /** Capability is temporarily absent; retain work for a later authorized run. */
    DEFERRED
}
