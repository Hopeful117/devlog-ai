package com.hopeful117.devlogai.followup;

/** A failure whose cause is already known where it happens. */
public class CodedFailureException extends IllegalStateException {

    private final FollowUpCode code;

    public CodedFailureException(FollowUpCode code, String message) {
        this(code, message, null);
    }

    public CodedFailureException(FollowUpCode code, String message, Throwable cause) {
        super(message, cause);
        this.code = code;
    }

    public FollowUpCode code() {
        return code;
    }
}
