package com.hopeful117.devlogai.followup;

import java.time.Duration;
import java.time.Instant;
import java.util.List;

/** Delays between automatic attempts (Story 0319 D1, D2). {@code failures} counts the failures so far. */
public final class RetrySchedule {

    static final List<Duration> DELAYS = List.of(
            Duration.ofMinutes(5), Duration.ofMinutes(30), Duration.ofHours(2), Duration.ofHours(8));
    private static final Duration DAILY = Duration.ofDays(1);

    private RetrySchedule() {
    }

    /** For a step that can call a provider: null after the last retry. */
    public static Instant bounded(int failures, Instant now) {
        return exhausted(failures) ? null : now.plus(DELAYS.get(Math.max(failures, 1) - 1));
    }

    /** For a step without such a cost: once a day after the last delay. */
    public static Instant thenDaily(int failures, Instant now) {
        return exhausted(failures) ? now.plus(DAILY) : bounded(failures, now);
    }

    public static boolean exhausted(int failures) {
        return failures > DELAYS.size();
    }

    /** Time covered by the growing delays, for a step that is tried at a fixed interval. */
    static Duration window() {
        return DELAYS.stream().reduce(Duration.ZERO, Duration::plus);
    }
}
