package com.hopeful117.devlogai.followup;

import com.hopeful117.devlogai.collection.workspace.GitCommandException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.AccessDeniedException;
import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;

class FailureClassifierTest {

    @ParameterizedTest
    @CsvSource(delimiter = '|', quoteCharacter = '"', value = {
            "fatal: unable to access 'https://x/': Could not resolve host: x | SOURCE_UNREACHABLE",
            "git@x: Permission denied (publickey). | SOURCE_UNREACHABLE",
            "fatal: repository '/gone' does not exist | SOURCE_UNREACHABLE",
            "fatal: '/gone' does not appear to be a git repository | SOURCE_UNREACHABLE",
            "fatal: could not read Username for 'https://x': terminal prompts disabled | SOURCE_UNREACHABLE",
            "error: open(\".git/objects/ab\"): Permission denied | WORKSPACE_PERMISSION",
            "fatal: detected dubious ownership in repository at '/x' | WORKSPACE_PERMISSION",
            "fatal: unable to access '/x/.git/config': Permission denied | WORKSPACE_PERMISSION",
            "fatal: Needed a single revision | REVISION_MISSING",
            "fatal: Not a valid commit name abc | REVISION_MISSING",
            "fatal: something new | INTERNAL"})
    void recognizesGitErrors(String output, FollowUpCode expected) {
        assertThat(FailureClassifier.fromGitOutput(output)).isEqualTo(expected);
        assertThat(FailureClassifier.classify(new IllegalStateException("wrapped",
                new GitCommandException("Git command failed (128): git fetch\n" + output, 128)))).isEqualTo(expected);
    }

    @Test
    void ignoresTheCommandThatGitRepeats() {
        assertThat(FailureClassifier.classify(new GitCommandException(
                "Git command failed (1): git clone https://x/bad object.git\nfatal: other", 1)))
                .isEqualTo(FollowUpCode.INTERNAL);
    }

    @Test
    void recognizesTimeoutsFilesAndKnownCauses() {
        assertThat(FailureClassifier.classify(new GitCommandException("Git command timed out: git fetch")))
                .isEqualTo(FollowUpCode.GIT_TIMEOUT);
        assertThat(FailureClassifier.classify(new UncheckedIOException(new AccessDeniedException("/x"))))
                .isEqualTo(FollowUpCode.WORKSPACE_PERMISSION);
        assertThat(FailureClassifier.classify(new GitCommandException("Unable to execute Git command",
                new IOException("error=13, Permission denied")))).isEqualTo(FollowUpCode.WORKSPACE_PERMISSION);
        assertThat(FailureClassifier.classify(new RuntimeException(
                new CodedFailureException(FollowUpCode.EMBEDDING_FAILED, "x")))).isEqualTo(FollowUpCode.EMBEDDING_FAILED);
        assertThat(FailureClassifier.classify(new RuntimeException())).isEqualTo(FollowUpCode.INTERNAL);
    }

    @Test
    void delaysGrowThenStopOrBecomeDaily() {
        Instant now = Instant.parse("2026-12-28T00:00:00Z");
        Duration[] expected = {Duration.ofMinutes(5), Duration.ofMinutes(30), Duration.ofHours(2), Duration.ofHours(8)};
        for (int failures = 1; failures <= 4; failures++) {
            assertThat(RetrySchedule.bounded(failures, now)).isEqualTo(now.plus(expected[failures - 1]));
            assertThat(RetrySchedule.thenDaily(failures, now)).isEqualTo(now.plus(expected[failures - 1]));
        }
        assertThat(RetrySchedule.bounded(5, now)).isNull();
        assertThat(RetrySchedule.thenDaily(5, now)).isEqualTo(now.plus(Duration.ofDays(1)));
    }
}
