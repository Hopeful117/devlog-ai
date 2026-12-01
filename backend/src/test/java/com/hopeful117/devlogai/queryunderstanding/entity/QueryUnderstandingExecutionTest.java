package com.hopeful117.devlogai.queryunderstanding.entity;

import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class QueryUnderstandingExecutionTest {

    @Test
    void terminalCompletionIsImmutableAgainstLateFallback() {
        QueryUnderstandingExecution execution = QueryUnderstandingExecution.builder()
                .id(UUID.randomUUID())
                .resolvedRevision("abc123")
                .revisionSource("STORY_TARGET")
                .originalQuestion("Where is authorization enforced?")
                .questionDigest("q".repeat(64))
                .requestDigest("r".repeat(64))
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.PROCESSING)
                .deadlineAt(Instant.now().plusSeconds(30))
                .build();

        execution.complete(Map.of("reformulation", "authorization enforcement",
                "concepts", java.util.List.of("authorization")), "d".repeat(64), Instant.now());
        execution.fallback("LATE_FAILURE", "must not overwrite", Instant.now());

        assertThat(execution.getStatus()).isEqualTo(QueryUnderstandingStatus.COMPLETED);
        assertThat(execution.getResultSnapshot()).containsEntry("reformulation", "authorization enforcement");
        assertThat(execution.getFailureCode()).isNull();
    }

    @Test
    void timeoutIsTerminalAndCannotBeClaimedAgain() {
        QueryUnderstandingExecution execution = QueryUnderstandingExecution.builder()
                .id(UUID.randomUUID())
                .resolvedRevision("abc123")
                .revisionSource("CURRENT_REVISION")
                .originalQuestion("How does retrieval work?")
                .questionDigest("q".repeat(64))
                .requestDigest("r".repeat(64))
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.RESERVED)
                .deadlineAt(Instant.now().minusSeconds(1))
                .build();

        execution.timeout(Instant.now());

        assertThat(execution.getStatus()).isEqualTo(QueryUnderstandingStatus.TIMED_OUT);
        assertThatThrownBy(() -> execution.markProcessing(Instant.now()))
                .isInstanceOf(IllegalStateException.class);
    }
}
