package com.hopeful117.devlogai.repositorycontext;

import java.util.function.Supplier;

/**
 * Story 0328: marks the context built for a Story Context Agent run. Its projection removes the text of
 * files that were not requested, so that text must not use the delivery budget. Other consumers keep it.
 */
public final class RequestedFilesOnly {
    private static final ThreadLocal<Boolean> ACTIVE = new ThreadLocal<>();

    private RequestedFilesOnly() { }

    public static <T> T during(Supplier<T> build) {
        Boolean previous = ACTIVE.get();
        ACTIVE.set(Boolean.TRUE);
        try {
            return build.get();
        } finally {
            if (previous == null) ACTIVE.remove();
        }
    }

    public static boolean active() {
        return ACTIVE.get() != null;
    }
}
