package com.hopeful117.devlogai.followup;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/** How DevLog follows one repository, step by step (ADR-062 D8, D11). */
public record SourceFollowUp(UUID sourceId, String sourceName, List<Step> steps) {

    public enum StepName { OBSERVE, IMPORT, ADR_INDEX }

    /** {@code ATTENTION}: DevLog no longer expects to succeed alone. */
    public enum State { OK, RUNNING, WAITING, RETRYING, ATTENTION, DISABLED }

    public enum Action {
        NONE, IMPORT_AGAIN, START_INDEX, CHECK_ACCESS, CHECK_CONFIGURATION, REVIEW_HISTORY, REVIEW_CONTENT
    }

    public SourceFollowUp {
        steps = List.copyOf(steps);
    }

    /** {@code code}, {@code since} and {@code attempts} describe the last failure or the reason for waiting. */
    public record Step(StepName step, State state, FollowUpCode code, Instant since, Integer attempts,
            Instant nextAttemptAt, Action action) {

        static Step of(StepName step, State state) {
            return new Step(step, state, null, null, null, null, Action.NONE);
        }

        static Step of(StepName step, State state, FollowUpCode code, Action action) {
            return new Step(step, state, code, null, null, null, action);
        }
    }
}
