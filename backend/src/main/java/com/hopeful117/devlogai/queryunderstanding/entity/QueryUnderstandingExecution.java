package com.hopeful117.devlogai.queryunderstanding.entity;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import org.springframework.data.annotation.CreatedDate;
import org.springframework.data.jpa.domain.support.AuditingEntityListener;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@Entity
@Table(name = "query_understanding_executions")
@Getter
@Builder
@NoArgsConstructor
@AllArgsConstructor
@EntityListeners(AuditingEntityListener.class)
public class QueryUnderstandingExecution {
    @Id
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "project_id", nullable = false, updatable = false)
    private Project project;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "story_id", updatable = false)
    private EngineeringStory story;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "source_id", updatable = false)
    private Source source;

    @Column(name = "resolved_revision", nullable = false, updatable = false, length = 128)
    private String resolvedRevision;

    @Column(name = "revision_source", nullable = false, updatable = false, length = 80)
    private String revisionSource;

    @Column(name = "original_question", nullable = false, updatable = false, columnDefinition = "TEXT")
    private String originalQuestion;

    @Column(name = "question_digest", nullable = false, updatable = false, length = 64)
    private String questionDigest;

    @Column(name = "request_digest", nullable = false, updatable = false, length = 64)
    private String requestDigest;

    @Column(name = "idempotency_key_hash", length = 64, updatable = false)
    private String idempotencyKeyHash;

    @Column(name = "idempotency_scope_hash", length = 64, updatable = false)
    private String idempotencyScopeHash;

    @Column(name = "story_context_operation_id", updatable = false)
    private UUID storyContextOperationId;

    @Column(name = "story_context_fencing_token", updatable = false)
    private Long storyContextFencingToken;

    @Column(name = "correlation_id", nullable = false, updatable = false, unique = true)
    private UUID correlationId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 30)
    private QueryUnderstandingStatus status;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "result_snapshot", columnDefinition = "jsonb")
    private Map<String, Object> resultSnapshot;

    @Column(name = "result_digest", length = 64)
    private String resultDigest;

    @Column(name = "failure_code", length = 100)
    private String failureCode;

    @Column(name = "failure_message", length = 1000)
    private String failureMessage;

    private Instant providerStartedAt;
    private Instant terminalAt;
    private Instant deadlineAt;

    @CreatedDate
    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    public void markProcessing(Instant startedAt) {
        if (status != QueryUnderstandingStatus.RESERVED) {
            throw new IllegalStateException("Query understanding execution is not reservable");
        }
        status = QueryUnderstandingStatus.PROCESSING;
        providerStartedAt = startedAt;
    }

    public void complete(Map<String, Object> result, String digest, Instant now) {
        if (status.isTerminal()) return;
        status = QueryUnderstandingStatus.COMPLETED;
        resultSnapshot = Map.copyOf(result);
        resultDigest = digest;
        terminalAt = now;
    }

    public void fallback(String code, String message, Instant now) {
        if (status.isTerminal()) return;
        status = QueryUnderstandingStatus.FALLBACK;
        failureCode = code;
        failureMessage = message == null ? null : message.substring(0, Math.min(1000, message.length()));
        terminalAt = now;
    }

    public void timeout(Instant now) {
        if (status.isTerminal()) return;
        status = QueryUnderstandingStatus.TIMED_OUT;
        failureCode = "QUERY_UNDERSTANDING_TIMEOUT";
        terminalAt = now;
    }
}
