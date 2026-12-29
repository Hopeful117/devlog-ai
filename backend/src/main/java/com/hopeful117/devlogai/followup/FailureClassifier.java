package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.collection.workspace.GitCommandException;

import java.io.IOException;
import java.nio.file.AccessDeniedException;
import java.util.List;
import java.util.Locale;

/**
 * Turns an error into a {@link FollowUpCode}. Git runs with {@code LC_ALL=C}, so its messages are in
 * English. Text that is not recognized is {@code INTERNAL}, which is retried and never misleads.
 */
public final class FailureClassifier {

    private static final List<String> PERMISSION = List.of(
            "permission denied", "dubious ownership", "insufficient permission");
    private static final List<String> UNREACHABLE = List.of(
            "permission denied (", "could not resolve host", "could not read username", "could not read password",
            "authentication failed", "unable to access '", "repository not found", "could not read from remote",
            "does not appear to be a git repository", "connection refused", "connection timed out",
            "connection reset", "the remote end hung up");
    private static final List<String> MISSING = List.of(
            "not a valid object name", "not a valid commit name", "needed a single revision", "bad object",
            "unknown revision", "bad revision", "could not get object info", "reported no revision");

    private FailureClassifier() {
    }

    public static FollowUpCode classify(Throwable failure) {
        int depth = 0;
        for (Throwable cause = failure; cause != null && depth < 10; cause = cause.getCause(), depth++) {
            FollowUpCode code = switch (cause) {
                case CodedFailureException coded -> coded.code();
                case AccessDeniedException ignored -> FollowUpCode.WORKSPACE_PERMISSION;
                case GitCommandException git -> git(git);
                case IOException io -> fromGitOutput(io.getMessage());
                default -> FollowUpCode.INTERNAL;
            };
            if (code != FollowUpCode.INTERNAL) return code;
        }
        return FollowUpCode.INTERNAL;
    }

    public static FollowUpCode fromGitOutput(String output) {
        if (output == null) return FollowUpCode.INTERNAL;
        String text = output.toLowerCase(Locale.ROOT);
        // An SSH refusal also says "permission denied", followed by the methods it tried.
        if (text.contains("permission denied (")) return FollowUpCode.SOURCE_UNREACHABLE;
        if (containsAny(text, PERMISSION)) return FollowUpCode.WORKSPACE_PERMISSION;
        if (containsAny(text, UNREACHABLE) || text.contains("repository '") && text.contains("' does not exist")) {
            return FollowUpCode.SOURCE_UNREACHABLE;
        }
        return containsAny(text, MISSING) ? FollowUpCode.REVISION_MISSING : FollowUpCode.INTERNAL;
    }

    private static FollowUpCode git(GitCommandException failure) {
        String message = failure.getMessage() == null ? "" : failure.getMessage();
        if (failure.getExitCode() == null) {
            return message.startsWith("Git command timed out") ? FollowUpCode.GIT_TIMEOUT : fromGitOutput(message);
        }
        // The first line repeats the command, which holds repository addresses and paths.
        int output = message.indexOf('\n');
        return output < 0 ? FollowUpCode.INTERNAL : fromGitOutput(message.substring(output + 1));
    }

    private static boolean containsAny(String text, List<String> fragments) {
        return fragments.stream().anyMatch(text::contains);
    }
}
