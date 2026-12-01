package com.hopeful117.devlogai.queryunderstanding.entity;

public enum QueryUnderstandingStatus {
    RESERVED,
    PROCESSING,
    COMPLETED,
    FALLBACK,
    TIMED_OUT;

    public boolean isTerminal() {
        return this == COMPLETED || this == FALLBACK || this == TIMED_OUT;
    }
}
