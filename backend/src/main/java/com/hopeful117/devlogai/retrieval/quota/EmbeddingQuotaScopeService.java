package com.hopeful117.devlogai.retrieval.quota;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.retrieval.client.EmbeddingProviderFailure;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class EmbeddingQuotaScopeService {
    public static final int MAX_AUTOMATIC_PROBES = 3;
    public static final Duration MIN_RETRY_AFTER = Duration.ofSeconds(1);
    private static final Duration LEASE_SAFETY_MARGIN = Duration.ofSeconds(10);
    private static final Set<String> SAFE_PROVIDER_CODES = Set.of(
            "RESOURCE_EXHAUSTED", "UNAUTHENTICATED", "PERMISSION_DENIED",
            "INVALID_ARGUMENT", "FAILED_PRECONDITION", "OUT_OF_RANGE",
            "UNAVAILABLE", "DEADLINE_EXCEEDED", "INTERNAL", "UNKNOWN",
            "HTTP_401", "HTTP_403", "HTTP_422", "HTTP_429", "HTTP_503",
            "EMBEDDING_RESPONSE_INVALID", "CORE_PROVIDER_NETWORK_ERROR",
            "CORE_PROVIDER_CLIENT_ERROR", "PROVIDER_TIMEOUT", "PROVIDER_NETWORK_ERROR");
    private static final Set<String> SAFE_CATEGORIES = Set.of(
            "QUOTA_RATE_LIMIT", "AUTHENTICATION", "TRANSIENT",
            "INVALID_INPUT", "INVALID_PROVIDER_RESPONSE");

    private final JdbcTemplate jdbc;
    private final EmbeddingQuotaProperties properties;
    private final Duration leaseDuration;
    private final Clock clock;

    public EmbeddingQuotaScopeService(
            JdbcTemplate jdbc,
            EmbeddingQuotaProperties properties,
            com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties clientProperties,
            Clock clock) {
        this.jdbc = jdbc;
        this.properties = properties;
        this.leaseDuration = clientProperties.timeout().plus(LEASE_SAFETY_MARGIN);
        this.clock = clock;
    }

    @Transactional
    public EmbeddingQuotaAdmission admit() {
        Instant now = clock.instant();
        ScopeRow scope = lockScope(now);
        releaseExpiredLeases(scope, now);
        scope = readScopeForUpdate();

        if (scope.state() == EmbeddingQuotaState.PROBING) {
            // A probe lease can only disappear by completing or expiring. If it
            // expired, recovery is manual: a late provider result is fenced out.
            if (countLeases(now) == 0) {
                transitionToSuspended(scope, "PROBE_INTERRUPTED", "PROBE_INTERRUPTED",
                        null, null, null, true, null, now);
            }
            return EmbeddingQuotaAdmission.denied(properties.provider(), properties.scopeId());
        }

        if (scope.state() == EmbeddingQuotaState.AVAILABLE) {
            UUID lease = insertLease(EmbeddingQuotaAdmissionKind.NORMAL, scope.version(), now);
            return new EmbeddingQuotaAdmission(
                    true, lease, EmbeddingQuotaAdmissionKind.NORMAL,
                    properties.provider(), properties.scopeId());
        }

        if (countLeases(now) != 0) {
            return EmbeddingQuotaAdmission.denied(properties.provider(), properties.scopeId());
        }

        boolean manuallyAuthorized = scope.manualResumeAuthorizedAt() != null;
        boolean automaticallyEligible = scope.eligibleAfter() != null
                && !scope.eligibleAfter().isAfter(now)
                && scope.automaticProbeAttempts() < MAX_AUTOMATIC_PROBES;
        if (!manuallyAuthorized && !automaticallyEligible) {
            if (scope.automaticProbeAttempts() >= MAX_AUTOMATIC_PROBES
                    && scope.eligibleAfter() != null) {
                jdbc.update("""
                        UPDATE embedding_quota_scopes
                           SET eligible_after = NULL, manual_resume_required = TRUE, updated_at = ?
                         WHERE provider = ? AND scope_id = ?
                        """, timestamp(now), properties.provider(), properties.scopeId());
            }
            return EmbeddingQuotaAdmission.denied(properties.provider(), properties.scopeId());
        }

        EmbeddingQuotaAdmissionKind kind = manuallyAuthorized
                ? EmbeddingQuotaAdmissionKind.MANUAL_PROBE
                : EmbeddingQuotaAdmissionKind.AUTO_PROBE;
        long fencingToken = scope.version() + 1;
        jdbc.update("""
                UPDATE embedding_quota_scopes
                   SET state = 'PROBING',
                       state_version = ?,
                       automatic_probe_attempts = automatic_probe_attempts + ?,
                       manual_resume_authorized_at = NULL,
                       eligible_after = NULL,
                       manual_resume_required = FALSE,
                       updated_at = ?
                 WHERE provider = ? AND scope_id = ?
                """,
                fencingToken, kind == EmbeddingQuotaAdmissionKind.AUTO_PROBE ? 1 : 0,
                timestamp(now), properties.provider(), properties.scopeId());
        UUID lease = insertLease(kind, fencingToken, now);
        insertEvent("PROBE_ADMITTED", EmbeddingQuotaState.SUSPENDED, EmbeddingQuotaState.PROBING,
                kind.name(), lease, null, null, null, null, null, now);
        return new EmbeddingQuotaAdmission(
                true, lease, kind, properties.provider(), properties.scopeId());
    }

    @Transactional
    public void recordSuccess(UUID leaseId) {
        LeaseRow lease = lockLeaseAndScope(leaseId);
        if (lease == null) return;
        Instant now = clock.instant();
        ScopeRow scope = readScopeForUpdate();
        if (lease.kind().isProbe() && !lease.leaseUntil().isAfter(now)) {
            if (scope.state() == EmbeddingQuotaState.PROBING
                    && lease.fencingToken() == scope.version()) {
                transitionToSuspended(scope, "PROBE_INTERRUPTED", "PROBE_INTERRUPTED",
                        null, null, null, true, null, now);
            }
            deleteLease(lease.id());
            return;
        }
        if (lease.kind().isProbe()
                && scope.state() == EmbeddingQuotaState.PROBING
                && lease.fencingToken() == scope.version()) {
            jdbc.update("""
                    UPDATE embedding_quota_scopes
                       SET state = 'AVAILABLE', state_version = state_version + 1,
                           automatic_probe_attempts = 0, suspension_reason = NULL,
                           suspended_at = NULL, eligible_after = NULL,
                           manual_resume_required = FALSE, manual_resume_authorized_at = NULL,
                           last_error_category = NULL, last_provider_code = NULL,
                           last_http_status = NULL, last_retry_after_seconds = NULL,
                           updated_at = ?
                     WHERE provider = ? AND scope_id = ?
                    """, timestamp(now), properties.provider(), properties.scopeId());
            insertEvent("PROBE_SUCCEEDED", EmbeddingQuotaState.PROBING, EmbeddingQuotaState.AVAILABLE,
                    lease.kind().name(), lease.id(), null, null, null, null, null, now);
        }
        deleteLease(lease.id());
    }

    @Transactional
    public void recordProviderFailure(UUID leaseId, EmbeddingProviderFailure failure) {
        recordProviderFailure(leaseId, failure.category(), failure.providerCode(),
                failure.httpStatus(), failure.retryAfterSeconds());
    }

    /**
     * Releases admission when the Engine reports that no capability is
     * configured. This is not a provider attempt and must not affect quota state.
     */
    @Transactional
    public void releaseUnattemptedAdmission(UUID leaseId) {
        LeaseRow lease = lockLeaseAndScope(leaseId);
        if (lease != null) {
            deleteLease(lease.id());
        }
    }

    @Transactional
    public void recordProviderFailure(
            UUID leaseId, String category, String providerCode, int httpStatus, Double retryAfterSeconds) {
        LeaseRow lease = lockLeaseAndScope(leaseId);
        if (lease == null) return;
        Instant now = clock.instant();
        ScopeRow scope = readScopeForUpdate();
        if (lease.kind().isProbe() && !lease.leaseUntil().isAfter(now)) {
            if (scope.state() == EmbeddingQuotaState.PROBING
                    && lease.fencingToken() == scope.version()) {
                transitionToSuspended(scope, "PROBE_INTERRUPTED", "PROBE_INTERRUPTED",
                        null, null, null, true, null, now);
            }
            deleteLease(lease.id());
            return;
        }
        String safeCategory = safeCategory(category);
        String safeCode = safeProviderCode(providerCode);
        Integer safeStatus = httpStatus >= 100 && httpStatus <= 599 ? httpStatus : null;

        if ("QUOTA_RATE_LIMIT".equalsIgnoreCase(safeCategory)) {
            int currentAttempts = scope.state() == EmbeddingQuotaState.AVAILABLE
                    ? 0 : scope.automaticProbeAttempts();
            RetryDecision retry = retryDecision(retryAfterSeconds);
            boolean exhausted = currentAttempts >= MAX_AUTOMATIC_PROBES;
            boolean manualRequired = exhausted || retry.delay() == null;
            Instant eligibleAfter = manualRequired ? null : now.plus(retry.delay());
            transitionToSuspended(scope, "QUOTA_RATE_LIMIT", safeCategory, safeCode,
                    safeStatus, retry.validRawSeconds(), manualRequired, eligibleAfter, now,
                    currentAttempts, lease.id());
        } else if (lease.kind().isProbe()) {
            RetryDecision retry = retryDecision(retryAfterSeconds);
            boolean transientFailure = "TRANSIENT".equalsIgnoreCase(safeCategory);
            boolean canRetry = transientFailure
                    && scope.automaticProbeAttempts() < MAX_AUTOMATIC_PROBES
                    && retry.delay() != null;
            transitionToSuspended(scope, transientFailure ? "PROBE_TRANSIENT" : "PROBE_PERMANENT",
                    safeCategory, safeCode, safeStatus, retry.validRawSeconds(),
                    !canRetry, canRetry ? now.plus(retry.delay()) : null, now,
                    scope.automaticProbeAttempts(), lease.id());
        }
        deleteLease(lease.id());
    }

    /** Read-only, unlike {@link #status()}: whether the suspension ends only with a person (Story 0319). */
    public boolean manualResumeRequired() {
        return jdbc.queryForList("""
                SELECT manual_resume_required FROM embedding_quota_scopes WHERE provider = ? AND scope_id = ?
                """, Boolean.class, properties.provider(), properties.scopeId()).contains(true);
    }

    @Transactional
    public EmbeddingQuotaStatus status() {
        Instant now = clock.instant();
        lockScope(now);
        releaseExpiredLeases(readScopeForUpdate(), now);
        ScopeRow scope = readScopeForUpdate();
        return new EmbeddingQuotaStatus(
                properties.provider(), properties.scopeId(), scope.state(), scope.reason(),
                scope.suspendedAt(), scope.eligibleAfter(), scope.manualResumeRequired(),
                scope.manualResumeAuthorizedAt() != null, scope.automaticProbeAttempts(),
                scope.lastCategory(), scope.lastProviderCode(), scope.lastHttpStatus(), scope.updatedAt());
    }

    @Transactional
    public EmbeddingQuotaStatus authorizeManualResume(
            AuthenticatedPrincipal principal, EmbeddingQuotaResumeReason reason) {
        return authorizeManualResume(principal, reason, false);
    }

    /**
     * Story 0270 A5-D2: {@code configuredAgentAllowed} is true only when the caller is the configured
     * MCP agent AND {@code devlog.retrieval.embedding.quota.agent-resume-enabled} is on (decided by the
     * controller). Every other rule — one exclusive probe, valid reason, resumable state, audit — is unchanged.
     */
    @Transactional
    public EmbeddingQuotaStatus authorizeManualResume(
            AuthenticatedPrincipal principal, EmbeddingQuotaResumeReason reason, boolean configuredAgentAllowed) {
        Instant now = clock.instant();
        ScopeRow scope = lockScope(now);
        releaseExpiredLeases(scope, now);
        scope = readScopeForUpdate();
        boolean human = principal != null
                && principal.kind() == com.hopeful117.devlogai.authorization.PrincipalKind.HUMAN;
        boolean agent = configuredAgentAllowed && principal != null && !principal.isDelegated()
                && principal.kind() == com.hopeful117.devlogai.authorization.PrincipalKind.AI_AGENT;
        if (!human && !agent) {
            throw new IllegalArgumentException("A human operator is required");
        }
        if (reason == null) throw new IllegalArgumentException("A resume reason is required");
        if (scope.state() != EmbeddingQuotaState.SUSPENDED
                || scope.manualResumeAuthorizedAt() != null
                || countLeases(now) != 0) {
            throw new IllegalStateException("Quota scope is not available for manual resume authorization");
        }
        jdbc.update("""
                UPDATE embedding_quota_scopes
                   SET manual_resume_authorized_at = ?, manual_resume_required = FALSE,
                       updated_at = ?
                 WHERE provider = ? AND scope_id = ?
                """, timestamp(now), timestamp(now), properties.provider(), properties.scopeId());
        insertEvent("MANUAL_RESUME_AUTHORIZED", EmbeddingQuotaState.SUSPENDED,
                EmbeddingQuotaState.SUSPENDED, human ? "OPERATOR_REQUEST" : "AGENT_REQUEST", null,
                boundedIdentity(principal.authenticationSource()), boundedIdentity(principal.principalId()),
                reason.name(),
                null, null, now);
        return status();
    }

    private ScopeRow lockScope(Instant now) {
        jdbc.update("""
                INSERT INTO embedding_quota_scopes (provider, scope_id, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT (provider, scope_id) DO NOTHING
                """, properties.provider(), properties.scopeId(), timestamp(now));
        return readScopeForUpdate();
    }

    private ScopeRow readScopeForUpdate() {
        return jdbc.queryForObject("""
                SELECT state, state_version, automatic_probe_attempts, suspension_reason,
                       suspended_at, eligible_after, manual_resume_required,
                       manual_resume_authorized_at, last_error_category, last_provider_code,
                       last_http_status, updated_at
                  FROM embedding_quota_scopes
                 WHERE provider = ? AND scope_id = ?
                 FOR UPDATE
                """, this::mapScope, properties.provider(), properties.scopeId());
    }

    private void releaseExpiredLeases(ScopeRow scope, Instant now) {
        int expiredProbe = jdbc.update("""
                DELETE FROM embedding_quota_call_leases
                 WHERE provider = ? AND scope_id = ?
                   AND admission_kind IN ('AUTO_PROBE', 'MANUAL_PROBE')
                   AND lease_until <= ?
                """, properties.provider(), properties.scopeId(), timestamp(now));
        jdbc.update("""
                DELETE FROM embedding_quota_call_leases
                 WHERE provider = ? AND scope_id = ? AND lease_until <= ?
                """, properties.provider(), properties.scopeId(), timestamp(now));
        if (scope.state() == EmbeddingQuotaState.PROBING && expiredProbe > 0) {
            transitionToSuspended(scope, "PROBE_INTERRUPTED", "PROBE_INTERRUPTED",
                    null, null, null, true, null, now);
        }
    }

    private UUID insertLease(EmbeddingQuotaAdmissionKind kind, long fencingToken, Instant now) {
        UUID id = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO embedding_quota_call_leases
                    (id, provider, scope_id, admission_kind, fencing_token, lease_until, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """, id, properties.provider(), properties.scopeId(), kind.name(), fencingToken,
                timestamp(now.plus(leaseDuration)), timestamp(now));
        return id;
    }

    private long countLeases(Instant now) {
        Long count = jdbc.queryForObject("""
                SELECT count(*) FROM embedding_quota_call_leases
                 WHERE provider = ? AND scope_id = ? AND lease_until > ?
                """, Long.class, properties.provider(), properties.scopeId(), timestamp(now));
        return count == null ? 0 : count;
    }

    private LeaseRow lockLeaseAndScope(UUID leaseId) {
        LeaseRow found = jdbc.query("""
                SELECT id, admission_kind, fencing_token, lease_until
                  FROM embedding_quota_call_leases
                 WHERE id = ? AND provider = ? AND scope_id = ?
                """, result -> result.next()
                ? new LeaseRow(result.getObject("id", UUID.class),
                        EmbeddingQuotaAdmissionKind.valueOf(result.getString("admission_kind")),
                        result.getLong("fencing_token"),
                        instant(result, "lease_until"))
                : null, leaseId, properties.provider(), properties.scopeId());
        if (found == null) return null;
        lockScope(clock.instant());
        return jdbc.query("""
                SELECT id, admission_kind, fencing_token, lease_until
                  FROM embedding_quota_call_leases
                 WHERE id = ? AND provider = ? AND scope_id = ?
                 FOR UPDATE
                """, result -> result.next()
                ? new LeaseRow(result.getObject("id", UUID.class),
                        EmbeddingQuotaAdmissionKind.valueOf(result.getString("admission_kind")),
                        result.getLong("fencing_token"),
                        instant(result, "lease_until"))
                : null, leaseId, properties.provider(), properties.scopeId());
    }

    private void transitionToSuspended(
            ScopeRow prior, String reason, String category, String providerCode,
            Integer httpStatus, Double retryAfterSeconds, boolean manualRequired,
            Instant eligibleAfter, Instant now) {
        transitionToSuspended(prior, reason, category, providerCode, httpStatus,
                retryAfterSeconds, manualRequired, eligibleAfter, now,
                prior.automaticProbeAttempts());
    }

    private void transitionToSuspended(
            ScopeRow prior, String reason, String category, String providerCode,
            Integer httpStatus, Double retryAfterSeconds, boolean manualRequired,
            Instant eligibleAfter, Instant now, int attempts) {
        transitionToSuspended(prior, reason, category, providerCode, httpStatus,
                retryAfterSeconds, manualRequired, eligibleAfter, now, attempts, null);
    }

    private void transitionToSuspended(
            ScopeRow prior, String reason, String category, String providerCode,
            Integer httpStatus, Double retryAfterSeconds, boolean manualRequired,
            Instant eligibleAfter, Instant now, int attempts, UUID leaseId) {
        jdbc.update("""
                UPDATE embedding_quota_scopes
                   SET state = 'SUSPENDED', state_version = state_version + 1,
                       automatic_probe_attempts = ?, suspension_reason = ?,
                       suspended_at = ?, eligible_after = ?, manual_resume_required = ?,
                       manual_resume_authorized_at = NULL, last_error_category = ?,
                       last_provider_code = ?, last_http_status = ?,
                       last_retry_after_seconds = ?, updated_at = ?
                 WHERE provider = ? AND scope_id = ?
                """, attempts, safeToken(reason, 80, "UNKNOWN"), timestamp(now),
                eligibleAfter == null ? null : timestamp(eligibleAfter), manualRequired,
                safeToken(category, 50, "UNKNOWN"),
                providerCode == null ? null : safeToken(providerCode, 100, "UNKNOWN"),
                httpStatus, retryAfterSeconds, timestamp(now),
                properties.provider(), properties.scopeId());
        insertEvent(reason, prior.state(), EmbeddingQuotaState.SUSPENDED,
                reason, leaseId, null, null, null, category, providerCode, now,
                httpStatus, retryAfterSeconds);
    }

    private void insertEvent(
            String event, EmbeddingQuotaState previous, EmbeddingQuotaState next,
            String reason, UUID leaseId, String actorIssuer, String actorSubject,
            String operatorReason, String category, String providerCode, Instant now) {
        insertEvent(event, previous, next, reason, leaseId, actorIssuer, actorSubject,
                operatorReason, category, providerCode, now, null, null);
    }

    private void insertEvent(
            String event, EmbeddingQuotaState previous, EmbeddingQuotaState next,
            String reason, UUID leaseId, String actorIssuer, String actorSubject,
            String operatorReason, String category, String providerCode, Instant now,
            Integer httpStatus, Double retryAfterSeconds) {
        jdbc.update("""
                INSERT INTO embedding_quota_scope_events
                    (provider, scope_id, event_type, previous_state, new_state, reason_code,
                     lease_id, actor_issuer, actor_subject, operator_reason, error_category,
                     provider_code, http_status, retry_after_seconds, occurred_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, properties.provider(), properties.scopeId(), safeToken(event, 40, "EVENT"),
                previous == null ? null : previous.name(), next.name(), safeToken(reason, 80, "UNKNOWN"),
                leaseId, actorIssuer, actorSubject, operatorReason,
                category == null ? null : safeToken(category, 50, "UNKNOWN"),
                providerCode == null ? null : safeToken(providerCode, 100, "UNKNOWN"),
                httpStatus, retryAfterSeconds, timestamp(now));
    }

    private void deleteLease(UUID leaseId) {
        jdbc.update("DELETE FROM embedding_quota_call_leases WHERE id = ?", leaseId);
    }

    private RetryDecision retryDecision(Double seconds) {
        if (seconds == null || !Double.isFinite(seconds) || seconds < 0
                || seconds > properties.maxRetryAfter().toSeconds()) {
            return new RetryDecision(null, null);
        }
        long delaySeconds = Math.max(MIN_RETRY_AFTER.toSeconds(), (long) Math.ceil(seconds));
        return new RetryDecision(Duration.ofSeconds(delaySeconds), seconds);
    }

    private static String safeToken(String value, int maxLength, String fallback) {
        if (value == null || value.isBlank()) return fallback;
        String safe = value.toUpperCase(Locale.ROOT).replaceAll("[^A-Z0-9._:-]", "_");
        return safe.substring(0, Math.min(safe.length(), maxLength));
    }

    private static String safeCategory(String value) {
        if (value == null) return "INVALID_PROVIDER_RESPONSE";
        String normalized = value.toUpperCase(Locale.ROOT);
        return SAFE_CATEGORIES.contains(normalized) ? normalized : "INVALID_PROVIDER_RESPONSE";
    }

    private static String safeProviderCode(String value) {
        if (value == null) return "UNKNOWN";
        String normalized = value.toUpperCase(Locale.ROOT);
        return SAFE_PROVIDER_CODES.contains(normalized) ? normalized : "UNKNOWN";
    }

    private static String boundedIdentity(String value) {
        if (value == null || value.isBlank()) return "UNKNOWN";
        return value.substring(0, Math.min(value.length(), 500));
    }

    private ScopeRow mapScope(ResultSet row, int ignored) throws SQLException {
        return new ScopeRow(
                EmbeddingQuotaState.valueOf(row.getString("state")),
                row.getLong("state_version"), row.getInt("automatic_probe_attempts"),
                row.getString("suspension_reason"), instant(row, "suspended_at"),
                instant(row, "eligible_after"), row.getBoolean("manual_resume_required"),
                instant(row, "manual_resume_authorized_at"), row.getString("last_error_category"),
                row.getString("last_provider_code"),
                (Integer) row.getObject("last_http_status"), instant(row, "updated_at"));
    }

    private static Instant instant(ResultSet row, String column) throws SQLException {
        Timestamp value = row.getTimestamp(column);
        return value == null ? null : value.toInstant();
    }

    private static Timestamp timestamp(Instant value) {
        return value == null ? null : Timestamp.from(value);
    }

    private record ScopeRow(
            EmbeddingQuotaState state,
            long version,
            int automaticProbeAttempts,
            String reason,
            Instant suspendedAt,
            Instant eligibleAfter,
            boolean manualResumeRequired,
            Instant manualResumeAuthorizedAt,
            String lastCategory,
            String lastProviderCode,
            Integer lastHttpStatus,
            Instant updatedAt) {}

    private record LeaseRow(
            UUID id, EmbeddingQuotaAdmissionKind kind, long fencingToken, Instant leaseUntil) {}
    private record RetryDecision(Duration delay, Double validRawSeconds) {}
}
