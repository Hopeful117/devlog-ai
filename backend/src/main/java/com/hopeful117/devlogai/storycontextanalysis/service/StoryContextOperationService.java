package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.shared.exception.ConflictException;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Durable per-operation replay guard. Transactions are deliberately limited to
 * reservation and state updates; callers perform all external work between them.
 */
@Service
@RequiredArgsConstructor
public class StoryContextOperationService {
    private final JdbcTemplate jdbc;
    private static final Duration LEGACY_RESERVATION_LEASE = Duration.ofMinutes(10);

    /**
     * Acquires a bounded owner lease. The database row lock is released when
     * this short transaction ends; no connection or transaction spans I/O.
     */
    @Transactional
    public AcquireResult acquire(
            String keyHash,
            String scopeHash,
            String submissionDigest,
            UUID confirmedAmbiguousOperationId,
            UUID ownerId,
            Instant now,
            Duration leaseDuration) {
        if ((keyHash == null) != (scopeHash == null)) {
            throw new IllegalArgumentException("operation key and scope must be supplied together");
        }
        if (leaseDuration == null || leaseDuration.isNegative() || leaseDuration.isZero()) {
            throw new IllegalArgumentException("lease duration must be positive");
        }
        if (keyHash == null) {
            UUID id = UUID.randomUUID();
            insert(id, null, null, submissionDigest, confirmedAmbiguousOperationId,
                    ownerId, 1, now, now.plus(leaseDuration));
            return AcquireResult.owned(read(id), null);
        }

        jdbc.queryForObject(
                "select pg_advisory_xact_lock(hashtextextended(?, 0))",
                Object.class, "story-context-operation:" + scopeHash + ":" + keyHash);
        List<Operation> existing = jdbc.query(
                """
                select operation_id, idempotency_scope_hash, submission_digest, status,
                       ai_task_id, query_understanding_execution_id, dispatch_state,
                       lease_owner_id, lease_expires_at, fencing_token,
                       confirmed_ambiguous_operation_id, terminal_reason
                from story_context_operations
                where idempotency_key_hash = ? and idempotency_scope_hash = ?
                for update
                """,
                (rs, row) -> operation(rs),
                keyHash, scopeHash);
        if (!existing.isEmpty()) {
            Operation operation = existing.getFirst();
            if (!submissionDigest.equals(operation.submissionDigest())) {
                throw new ConflictException("Idempotency-Key was already used for a different request");
            }
            if (!java.util.Objects.equals(
                    confirmedAmbiguousOperationId, operation.confirmedAmbiguousOperationId())) {
                throw new ConflictException("Idempotency-Key was replayed with different confirmation");
            }
            return acquireExisting(operation, ownerId, now, leaseDuration);
        }

        String priorSql = """
                select operation_id, idempotency_scope_hash, submission_digest, status,
                       ai_task_id, query_understanding_execution_id, dispatch_state,
                       lease_owner_id, lease_expires_at, fencing_token,
                       confirmed_ambiguous_operation_id, terminal_reason
                from story_context_operations
                where idempotency_scope_hash = ? and submission_digest = ?
                  and status = 'REMOTE_OUTCOME_UNKNOWN'
                """;
        String priorOrder = """
                order by created_at desc
                for update
                """;
        List<Operation> prior = confirmedAmbiguousOperationId == null
                ? jdbc.query(priorSql + priorOrder, (rs, row) -> operation(rs), scopeHash, submissionDigest)
                : jdbc.query(priorSql + " and operation_id = ? " + priorOrder,
                        (rs, row) -> operation(rs), scopeHash, submissionDigest,
                        confirmedAmbiguousOperationId);
        if (!prior.isEmpty()) {
            Operation ambiguous = prior.getFirst();
            if (!ambiguous.operationId().equals(confirmedAmbiguousOperationId)) {
                return AcquireResult.confirmationRequired(ambiguous);
            }
        } else if (confirmedAmbiguousOperationId != null) {
            throw new ConflictException("Ambiguous operation confirmation is stale or incompatible");
        }

        UUID id = UUID.randomUUID();
        insert(id, keyHash, scopeHash, submissionDigest, confirmedAmbiguousOperationId,
                ownerId, 1, now, now.plus(leaseDuration));
        return AcquireResult.owned(read(id), prior.isEmpty() ? null : prior.getFirst());
    }

    private AcquireResult acquireExisting(
            Operation operation, UUID ownerId, Instant now, Duration leaseDuration) {
        if (operation.isTerminal() || operation.aiTaskId() != null
                && ("ACCEPTED".equals(operation.dispatchState())
                    || "UNKNOWN".equals(operation.dispatchState()))) {
            return AcquireResult.replay(operation);
        }
        if (operation.leaseExpiresAt() != null && operation.leaseExpiresAt().isAfter(now)) {
            return AcquireResult.active(operation);
        }
        if (operation.leaseOwnerId() != null) {
            terminalizeExpired(operation, now);
            return AcquireResult.replay(read(operation.operationId()));
        }
        terminalizeUnowned(operation, now);
        return AcquireResult.replay(read(operation.operationId()));
    }

    private void terminalizeUnowned(Operation operation, Instant now) {
        boolean remoteMayHaveStarted = operation.dispatchState().equals("IN_FLIGHT")
                || operation.status().equals("AUXILIARY_IN_PROGRESS")
                || operation.status().equals("DISPATCHING")
                || operation.status().equals("SUBMITTED");
        String terminal = remoteMayHaveStarted ? "REMOTE_OUTCOME_UNKNOWN" : "INTERRUPTED";
        String dispatch = remoteMayHaveStarted ? "UNKNOWN" : operation.dispatchState();
        int updated = jdbc.update("""
                update story_context_operations
                set status = ?, dispatch_state = ?, terminal_reason = ?,
                    fencing_token = fencing_token + 1, updated_at = ?
                where operation_id = ? and lease_owner_id is null
                  and status not in ('COMPLETED', 'FAILED', 'TIMED_OUT',
                                     'INTERRUPTED', 'REMOTE_OUTCOME_UNKNOWN')
                """, terminal, dispatch, "OWNER_LEASE_MISSING",
                java.sql.Timestamp.from(now), operation.operationId());
        failUndispatchedTask(updated, operation, remoteMayHaveStarted, now);
    }

    private void terminalizeExpired(Operation operation, Instant now) {
        boolean remoteMayHaveStarted = operation.status().equals("AUXILIARY_IN_PROGRESS")
                || operation.status().equals("DISPATCHING")
                || operation.dispatchState().equals("IN_FLIGHT")
                || operation.status().equals("SUBMITTED");
        String terminal = remoteMayHaveStarted ? "REMOTE_OUTCOME_UNKNOWN" : "INTERRUPTED";
        String dispatch = remoteMayHaveStarted ? "UNKNOWN" : operation.dispatchState();
        int updated = jdbc.update("""
                update story_context_operations
                set status = ?, dispatch_state = ?, terminal_reason = ?,
                    lease_owner_id = null, lease_expires_at = null,
                    fencing_token = fencing_token + 1, updated_at = ?
                where operation_id = ? and fencing_token = ?
                  and lease_expires_at <= ?
                """, terminal, dispatch, "OWNER_LEASE_EXPIRED",
                java.sql.Timestamp.from(now), operation.operationId(),
                operation.fencingToken(), java.sql.Timestamp.from(now));
        failUndispatchedTask(updated, operation, remoteMayHaveStarted, now);
    }

    private void failUndispatchedTask(
            int updated, Operation operation, boolean remoteMayHaveStarted, Instant now) {
        if (updated == 1 && !remoteMayHaveStarted && operation.aiTaskId() != null) {
            jdbc.update("""
                    update ai_tasks
                    set status = 'FAILED', failure_code = 'STORY_CONTEXT_OPERATION_INTERRUPTED',
                        failure_message = 'Story Context operation expired before final dispatch',
                        completed_at = ?
                    where id = ? and status = 'CREATED'
                    """, java.sql.Timestamp.from(now), operation.aiTaskId());
            jdbc.update("""
                    update analyses
                    set status = 'FAILED', completed_at = ?
                    where id = (select analysis_id from ai_tasks where id = ?)
                      and status = 'IN_PROGRESS'
                    """, java.sql.Timestamp.from(now), operation.aiTaskId());
        }
    }

    @Transactional
    public void renew(Lease lease, Instant now, Duration duration) {
        int updated = jdbc.update("""
                update story_context_operations
                set lease_expires_at = ?, updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and lease_expires_at > ?
                  and status not in ('COMPLETED', 'FAILED', 'TIMED_OUT',
                                     'INTERRUPTED', 'REMOTE_OUTCOME_UNKNOWN')
                """, java.sql.Timestamp.from(now.plus(duration)), java.sql.Timestamp.from(now),
                lease.operationId(), lease.ownerId(), lease.fencingToken(),
                java.sql.Timestamp.from(now));
        requireOwner(updated);
    }

    @Transactional
    public void linkQueryExecution(Lease lease, UUID queryExecutionId) {
        int updated = jdbc.update(
                """
                update story_context_operations
                set query_understanding_execution_id = ?, status = 'AUXILIARY_IN_PROGRESS',
                    updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and lease_expires_at > ?
                  and (query_understanding_execution_id is null
                       or query_understanding_execution_id = ?)
                """,
                queryExecutionId, java.sql.Timestamp.from(Instant.now()), lease.operationId(),
                lease.ownerId(), lease.fencingToken(), java.sql.Timestamp.from(Instant.now()),
                queryExecutionId);
        requireOwner(updated);
    }

    @Transactional
    public void auxiliaryCompleted(Lease lease, UUID queryExecutionId) {
        int updated = jdbc.update("""
                update story_context_operations
                set status = 'AUXILIARY_COMPLETED', updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and query_understanding_execution_id = ? and lease_expires_at > ?
                """, java.sql.Timestamp.from(Instant.now()), lease.operationId(),
                lease.ownerId(), lease.fencingToken(), queryExecutionId,
                java.sql.Timestamp.from(Instant.now()));
        requireOwner(updated);
    }

    /** Must join the transaction that creates and snapshots the AiTask. */
    @Transactional
    public void taskCreated(Lease lease, UUID aiTaskId) {
        int updated = jdbc.update("""
                update story_context_operations
                set ai_task_id = ?, status = 'TASK_CREATED', dispatch_state = 'READY',
                    updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and ai_task_id is null and lease_expires_at > ?
                """, aiTaskId, java.sql.Timestamp.from(Instant.now()), lease.operationId(),
                lease.ownerId(), lease.fencingToken(), java.sql.Timestamp.from(Instant.now()));
        requireOwner(updated);
    }

    @Transactional
    public void beginDispatch(Lease lease) {
        int updated = jdbc.update("""
                update story_context_operations
                set status = 'DISPATCHING', dispatch_state = 'IN_FLIGHT', updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and dispatch_state = 'READY' and lease_expires_at > ?
                """, java.sql.Timestamp.from(Instant.now()), lease.operationId(),
                lease.ownerId(), lease.fencingToken(), java.sql.Timestamp.from(Instant.now()));
        requireOwner(updated);
    }

    @Transactional
    public void dispatchAccepted(Lease lease) {
        int updated = jdbc.update("""
                update story_context_operations
                set status = case when status in ('COMPLETED', 'FAILED', 'TIMED_OUT')
                                  then status else 'SUBMITTED' end,
                    dispatch_state = 'ACCEPTED',
                    lease_owner_id = null, lease_expires_at = null,
                    fencing_token = fencing_token + 1, updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and dispatch_state in ('IN_FLIGHT', 'ACCEPTED')
                """, java.sql.Timestamp.from(Instant.now()), lease.operationId(),
                lease.ownerId(), lease.fencingToken());
        requireOwner(updated);
    }

    @Transactional
    public void callbackResolved(UUID operationId, boolean completed) {
        jdbc.update("""
                update story_context_operations
                set status = ?, dispatch_state = 'ACCEPTED', updated_at = ?
                where operation_id = ? and dispatch_state in ('IN_FLIGHT', 'UNKNOWN', 'ACCEPTED')
                  and status not in ('INTERRUPTED', 'COMPLETED', 'FAILED', 'TIMED_OUT')
                """, completed ? "COMPLETED" : "FAILED",
                java.sql.Timestamp.from(Instant.now()), operationId);
    }

    @Transactional
    public void callbackResolvedForTask(UUID aiTaskId, boolean completed) {
        jdbc.query("""
                select operation_id from story_context_operations where ai_task_id = ?
                """, rs -> {
            if (rs.next()) callbackResolved(rs.getObject(1, UUID.class), completed);
        }, aiTaskId);
    }

    @Transactional
    public void terminalize(Lease lease, String terminalStatus, String reason) {
        if (!List.of("INTERRUPTED", "REMOTE_OUTCOME_UNKNOWN", "FAILED", "TIMED_OUT")
                .contains(terminalStatus)) {
            throw new IllegalArgumentException("Unsupported terminal operation status");
        }
        int updated = jdbc.update("""
                update story_context_operations
                set status = ?, dispatch_state = case when ? = 'REMOTE_OUTCOME_UNKNOWN'
                    then 'UNKNOWN' else dispatch_state end,
                    terminal_reason = ?, lease_owner_id = null, lease_expires_at = null,
                    fencing_token = fencing_token + 1, updated_at = ?
                where operation_id = ? and lease_owner_id = ? and fencing_token = ?
                  and lease_expires_at > ?
                """, terminalStatus, terminalStatus, reason, java.sql.Timestamp.from(Instant.now()),
                lease.operationId(), lease.ownerId(), lease.fencingToken(),
                java.sql.Timestamp.from(Instant.now()));
        requireOwner(updated);
    }

    private void requireOwner(int updated) {
        if (updated != 1) throw new IllegalStateException("Story Context operation lease was lost");
    }

    public Operation read(UUID operationId) {
        return jdbc.queryForObject("""
                select operation_id, idempotency_scope_hash, submission_digest, status,
                       ai_task_id, query_understanding_execution_id, dispatch_state,
                       lease_owner_id, lease_expires_at, fencing_token,
                       confirmed_ambiguous_operation_id, terminal_reason
                from story_context_operations where operation_id = ?
                """, (rs, row) -> operation(rs), operationId);
    }

    private Operation operation(java.sql.ResultSet rs) throws java.sql.SQLException {
        java.sql.Timestamp expires = rs.getTimestamp("lease_expires_at");
        return new Operation(
                rs.getObject("operation_id", UUID.class),
                rs.getString("idempotency_scope_hash"),
                rs.getString("submission_digest"),
                rs.getString("status"),
                rs.getObject("ai_task_id", UUID.class),
                rs.getObject("query_understanding_execution_id", UUID.class),
                rs.getString("dispatch_state"),
                rs.getObject("lease_owner_id", UUID.class),
                expires == null ? null : expires.toInstant(),
                rs.getLong("fencing_token"),
                rs.getObject("confirmed_ambiguous_operation_id", UUID.class),
                rs.getString("terminal_reason"));
    }

    private void insert(UUID id, String keyHash, String scopeHash, String digest,
                        UUID confirmedOperationId, UUID ownerId, long token,
                        Instant now, Instant leaseUntil) {
        jdbc.update("""
                insert into story_context_operations
                    (operation_id, idempotency_key_hash, idempotency_scope_hash,
                     submission_digest, status, confirmed_ambiguous_operation_id,
                     lease_owner_id, lease_expires_at, fencing_token, created_at, updated_at)
                values (?, ?, ?, ?, 'RESERVED', ?, ?, ?, ?, ?, ?)
                """, id, keyHash, scopeHash, digest, confirmedOperationId, ownerId,
                java.sql.Timestamp.from(leaseUntil), token,
                java.sql.Timestamp.from(now), java.sql.Timestamp.from(now));
    }

    /** Legacy reservation API retained for callers outside the canonical agent. */
    @Transactional
    public Reservation reserve(String keyHash, String scopeHash, String submissionDigest) {
        if ((keyHash == null) != (scopeHash == null)) {
            throw new IllegalArgumentException("operation key and scope must be supplied together");
        }
        if (keyHash == null) {
            UUID id = UUID.randomUUID();
            Instant now = Instant.now();
            insert(id, null, null, submissionDigest, null, UUID.randomUUID(), 1,
                    now, now.plus(LEGACY_RESERVATION_LEASE));
            return new Reservation(id, null, true, false);
        }
        jdbc.queryForObject(
                "select pg_advisory_xact_lock(hashtextextended(?, 0))",
                Object.class, "story-context-operation:" + scopeHash + ":" + keyHash);
        var existing = jdbc.query("""
                select operation_id, submission_digest, status, ai_task_id
                from story_context_operations
                where idempotency_key_hash = ? and idempotency_scope_hash = ?
                """, (rs, row) -> new Reservation(
                rs.getObject("operation_id", UUID.class), rs.getObject("ai_task_id", UUID.class),
                false, rs.getString("status").equals("RESERVED")), keyHash, scopeHash);
        if (!existing.isEmpty()) {
            Reservation reservation = existing.getFirst();
            if (!submissionDigest.equals(jdbc.queryForObject(
                    "select submission_digest from story_context_operations where operation_id = ?",
                    String.class, reservation.operationId()))) {
                throw new ConflictException("Idempotency-Key was already used for a different request");
            }
            if (reservation.aiTaskId() == null) {
                throw new ConflictException("Story Context operation is already in progress");
            }
            return reservation;
        }
        UUID id = UUID.randomUUID();
        Instant now = Instant.now();
        insert(id, keyHash, scopeHash, submissionDigest, null, UUID.randomUUID(), 1,
                now, now.plus(LEGACY_RESERVATION_LEASE));
        return new Reservation(id, null, true, false);
    }

    public record Reservation(UUID operationId, UUID aiTaskId, boolean owner, boolean inProgress) { }

    public record Lease(UUID operationId, UUID ownerId, long fencingToken) { }

    public record Operation(
            UUID operationId, String scopeHash, String submissionDigest, String status,
            UUID aiTaskId, UUID queryExecutionId, String dispatchState,
            UUID leaseOwnerId, Instant leaseExpiresAt, long fencingToken,
            UUID confirmedAmbiguousOperationId, String terminalReason) {
        public boolean isTerminal() {
            return List.of("COMPLETED", "FAILED", "TIMED_OUT", "INTERRUPTED",
                    "REMOTE_OUTCOME_UNKNOWN").contains(status);
        }
        public Lease lease() {
            return new Lease(operationId, leaseOwnerId, fencingToken);
        }
    }

    public record AcquireResult(
            String disposition, Operation operation, Operation ambiguousPriorOperation) {
        static AcquireResult owned(Operation operation, Operation prior) {
            return new AcquireResult("OWNED", operation, prior);
        }
        static AcquireResult replay(Operation operation) {
            return new AcquireResult("REPLAY", operation, null);
        }
        static AcquireResult active(Operation operation) {
            return new AcquireResult("ACTIVE", operation, null);
        }
        static AcquireResult confirmationRequired(Operation prior) {
            return new AcquireResult("CONFIRMATION_REQUIRED", prior, prior);
        }
        public boolean owned() { return "OWNED".equals(disposition); }
    }

}
