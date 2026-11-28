package com.hopeful117.devlogai.ai.task.entity;

import com.hopeful117.devlogai.analysis.entity.Analysis;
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
@Table(
        name = "ai_tasks",
        uniqueConstraints = @UniqueConstraint(
                name = "uk_ai_task_correlation_id",
                columnNames = "correlation_id"
        )
)
@Getter
@Setter
@Builder
@AllArgsConstructor
@NoArgsConstructor
@EntityListeners(AuditingEntityListener.class)
public class AiTask {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "analysis_id", nullable = false, updatable = false)
    private Analysis analysis;

    @Column(name = "correlation_id", nullable = false, unique = true, updatable = false)
    private UUID correlationId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, updatable = false)
    private AiTaskType taskType;

    @Column(name = "intent_id", length = 80, updatable = false)
    private String intentId;

    @Column(name = "intent_version", length = 20, updatable = false)
    private String intentVersion;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "intent_snapshot", updatable = false, columnDefinition = "jsonb")
    private Map<String, Object> intentSnapshot;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "user_guidance_snapshot", updatable = false, columnDefinition = "jsonb")
    private Map<String, Object> userGuidanceSnapshot;

    @Column(name = "prompt_request_id", updatable = false)
    private UUID promptRequestId;

    @Column(name = "prompt_version", length = 100)
    private String promptVersion;

    @Column(name = "provider", length = 100)
    private String provider;

    @Column(name = "model_identifier", length = 255)
    private String modelIdentifier;

    @Column(name = "prompt_content_digest", length = 64)
    private String promptContentDigest;

    @Column(name = "context_digest", length = 64)
    private String contextDigest;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "selected_knowledge_snapshot", columnDefinition = "jsonb")
    private Map<String, Object> selectedKnowledgeSnapshot;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "ai_reference_mapping_snapshot", columnDefinition = "jsonb")
    private Map<String, Object> aiReferenceMappingSnapshot;

    @Column(name = "selection_version", length = 100)
    private String selectionVersion;

    @Column(name = "selection_digest", length = 64)
    private String selectionDigest;

    @Column(name = "projection_digest", length = 64)
    private String projectionDigest;

    @Column(name = "credential_binding_id")
    private UUID credentialBindingId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    @Builder.Default
    private AiTaskStatus status = AiTaskStatus.CREATED;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(nullable = false, columnDefinition = "jsonb")
    private Map<String, Object> contextSnapshot;

    /**
     * Mutable, task-owned execution state. Kept separate from the immutable
     * submitted context snapshot and reference mapping.
     */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "investigation_state", columnDefinition = "jsonb")
    private Map<String, Object> investigationState;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "synthesis_snapshot", columnDefinition = "jsonb")
    private Map<String, Object> synthesisSnapshot;

    @Column(length = 255)
    private String externalJobId;

    @Column(name = "ai_engine_accepted_at")
    private Instant aiEngineAcceptedAt;

    @Column(name = "ai_engine_submission_duration_ms")
    private Long aiEngineSubmissionDurationMs;

    @Column(name = "ai_engine_submission_error", columnDefinition = "TEXT")
    private String aiEngineSubmissionError;

    @Column(name = "terminal_callback_digest", length = 64)
    private String terminalCallbackDigest;

    @Column(name = "submission_digest", length = 64)
    private String submissionDigest;

    @Column(name = "idempotency_key_hash", length = 64)
    private String idempotencyKeyHash;

    @Column(name = "idempotency_scope_hash", length = 64)
    private String idempotencyScopeHash;

    @Column(name = "parent_snapshot_id", updatable = false)
    private UUID parentSnapshotId;

    @Column(name = "follow_up_request_digest", length = 64, updatable = false)
    private String followUpRequestDigest;

    @Column(nullable = false)
    @Builder.Default
    private int attemptCount = 0;

    @Column(length = 100)
    private String failureCode;

    @Column(columnDefinition = "TEXT")
    private String failureMessage;

    @Column(name = "last_callback_failure_code", length = 100)
    private String lastCallbackFailureCode;

    @Column(name = "last_callback_failure_status", length = 30)
    private String lastCallbackFailureStatus;

    @Column(name = "last_callback_failure_message", columnDefinition = "TEXT")
    private String lastCallbackFailureMessage;

    @Column(name = "last_callback_failure_at")
    private Instant lastCallbackFailureAt;

    @Column(nullable = false, updatable = false)
    @CreatedDate
    private Instant createdAt;

    private Instant submittedAt;

    private Instant startedAt;

    private Instant completedAt;

    @Column(name = "deadline_at")
    private Instant deadlineAt;

    @Column(name = "terminal_reason", length = 100)
    private String terminalReason;

    @Column(name = "recovery_action", length = 100)
    private String recoveryAction;
}
