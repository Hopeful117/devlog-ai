package com.hopeful117.devlogai.retrieval.quota;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.retrieval.client.EmbeddingProviderFailure;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.when;

@SpringBootTest
@Testcontainers
@TestPropertySource(properties = {
        "devlog.retrieval.embedding.quota.provider=quota-test",
        "devlog.retrieval.embedding.quota.scope-id=default",
        "devlog.retrieval.embedding.quota.max-retry-after=24h"
})
class EmbeddingQuotaScopeServiceTest {
    private static final Instant START = Instant.parse("2026-12-01T12:00:00Z");

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @Autowired
    private EmbeddingQuotaScopeService service;

    @Autowired
    private JdbcTemplate jdbc;

    @MockitoBean
    private Clock clock;

    private final AtomicReference<Instant> now = new AtomicReference<>(START);

    @BeforeEach
    void resetScopeAndClock() {
        now.set(START);
        when(clock.instant()).thenAnswer(invocation -> now.get());
        jdbc.update("DELETE FROM embedding_quota_scope_events WHERE provider = 'quota-test' AND scope_id = 'default'");
        jdbc.update("DELETE FROM embedding_quota_call_leases WHERE provider = 'quota-test' AND scope_id = 'default'");
        jdbc.update("DELETE FROM embedding_quota_scopes WHERE provider = 'quota-test' AND scope_id = 'default'");
    }

    @Test
    void quotaFailurePersistsAndBlocksCallsUntilAtLeastOneSecondThenAllowsOneProbe() {
        EmbeddingQuotaAdmission normal = service.admit();
        assertThat(normal.kind()).isEqualTo(EmbeddingQuotaAdmissionKind.NORMAL);
        service.recordProviderFailure(normal.leaseId(), quotaFailure(0.0));

        EmbeddingQuotaStatus suspended = service.status();
        assertThat(suspended.state()).isEqualTo(EmbeddingQuotaState.SUSPENDED);
        assertThat(suspended.eligibleAfter()).isEqualTo(START.plusSeconds(1));
        assertThat(suspended.manualResumeRequired()).isFalse();
        assertThat(service.admit().admitted()).isFalse();

        now.set(START.plusSeconds(1));
        EmbeddingQuotaAdmission probe = service.admit();
        assertThat(probe.admitted()).isTrue();
        assertThat(probe.kind()).isEqualTo(EmbeddingQuotaAdmissionKind.AUTO_PROBE);
        assertThat(service.status().state()).isEqualTo(EmbeddingQuotaState.PROBING);
    }

    @Test
    void quotaRetriesAreBoundedAndManualResumeUsesOneRealProbe() {
        service.recordProviderFailure(service.admit().leaseId(), quotaFailure(0.0));
        for (int attempt = 1; attempt <= EmbeddingQuotaScopeService.MAX_AUTOMATIC_PROBES; attempt++) {
            now.set(now.get().plusSeconds(attempt == 1 ? 1 : 60));
            EmbeddingQuotaAdmission probe = service.admit();
            assertThat(probe.kind()).isEqualTo(EmbeddingQuotaAdmissionKind.AUTO_PROBE);
            assertThat(service.status().automaticProbeAttempts()).isEqualTo(attempt);
            service.recordProviderFailure(probe.leaseId(), quotaFailure(60.0));
        }

        EmbeddingQuotaStatus exhausted = service.status();
        assertThat(exhausted.state()).isEqualTo(EmbeddingQuotaState.SUSPENDED);
        assertThat(exhausted.manualResumeRequired()).isTrue();
        assertThat(exhausted.eligibleAfter()).isNull();
        assertThat(service.admit().admitted()).isFalse();

        AuthenticatedPrincipal operator = new AuthenticatedPrincipal(
                "operator-123", PrincipalKind.HUMAN, "https://issuer.example");
        EmbeddingQuotaStatus authorized = service.authorizeManualResume(
                operator, EmbeddingQuotaResumeReason.PROVIDER_STATUS_CONFIRMED);
        assertThat(authorized.manualResumeAuthorized()).isTrue();
        assertThatThrownBy(() -> service.authorizeManualResume(
                operator, EmbeddingQuotaResumeReason.PROVIDER_STATUS_CONFIRMED))
                .isInstanceOf(IllegalStateException.class);
        EmbeddingQuotaAdmission manualProbe = service.admit();
        assertThat(manualProbe.kind()).isEqualTo(EmbeddingQuotaAdmissionKind.MANUAL_PROBE);
        assertThat(service.admit().admitted()).isFalse();
        service.recordSuccess(manualProbe.leaseId());
        assertThat(service.status().state()).isEqualTo(EmbeddingQuotaState.AVAILABLE);
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM embedding_quota_scope_events
                 WHERE provider = 'quota-test' AND scope_id = 'default'
                   AND event_type = 'MANUAL_RESUME_AUTHORIZED'
                   AND actor_subject = 'operator-123'
                   AND operator_reason = 'PROVIDER_STATUS_CONFIRMED'
                """, Integer.class)).isEqualTo(1);
    }

    @Test
    void invalidNegativeNonFiniteAndOverWindowRetryAfterRequireManualResume() {
        List<Double> invalidValues = new ArrayList<>();
        invalidValues.add(-1.0);
        invalidValues.add(Double.NaN);
        invalidValues.add(86_400.1);
        for (Double invalid : invalidValues) {
            jdbc.update("DELETE FROM embedding_quota_scope_events WHERE provider='quota-test' AND scope_id='default'");
            jdbc.update("DELETE FROM embedding_quota_call_leases WHERE provider='quota-test' AND scope_id='default'");
            jdbc.update("DELETE FROM embedding_quota_scopes WHERE provider='quota-test' AND scope_id='default'");
            service.recordProviderFailure(service.admit().leaseId(), quotaFailure(invalid));
            EmbeddingQuotaStatus status = service.status();
            assertThat(status.state()).isEqualTo(EmbeddingQuotaState.SUSPENDED);
            assertThat(status.eligibleAfter()).isNull();
            assertThat(status.manualResumeRequired()).isTrue();
        }
    }

    @Test
    void unknownProbeFailureCategoryFailsClosedToManualRecovery() {
        service.recordProviderFailure(service.admit().leaseId(), quotaFailure(0.0));
        now.set(START.plusSeconds(1));
        EmbeddingQuotaAdmission probe = service.admit();

        service.recordProviderFailure(
                probe.leaseId(), "UNRECOGNIZED_PROVIDER_CATEGORY",
                "UNEXPECTED_PROVIDER_CODE", 502, 5.0);

        EmbeddingQuotaStatus status = service.status();
        assertThat(status.state()).isEqualTo(EmbeddingQuotaState.SUSPENDED);
        assertThat(status.manualResumeRequired()).isTrue();
        assertThat(status.eligibleAfter()).isNull();
        assertThat(status.lastErrorCategory()).isEqualTo("INVALID_PROVIDER_RESPONSE");
        assertThat(status.lastProviderCode()).isEqualTo("UNKNOWN");
    }

    @Test
    void concurrentDueCallersAcquireOnlyOneProbe() throws Exception {
        service.recordProviderFailure(service.admit().leaseId(), quotaFailure(0.0));
        now.set(START.plusSeconds(1));
        int callers = 8;
        var executor = Executors.newFixedThreadPool(callers);
        CountDownLatch ready = new CountDownLatch(callers);
        CountDownLatch start = new CountDownLatch(1);
        List<java.util.concurrent.Future<EmbeddingQuotaAdmission>> futures = new ArrayList<>();
        try {
            for (int i = 0; i < callers; i++) {
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    if (!start.await(2, TimeUnit.SECONDS)) throw new IllegalStateException("test start timed out");
                    return service.admit();
                }));
            }
            assertThat(ready.await(2, TimeUnit.SECONDS)).isTrue();
            start.countDown();
            long admitted = 0;
            for (var future : futures) {
                if (future.get(5, TimeUnit.SECONDS).admitted()) admitted++;
            }
            assertThat(admitted).isEqualTo(1);
            assertThat(service.status().state()).isEqualTo(EmbeddingQuotaState.PROBING);
        } finally {
            executor.shutdownNow();
        }
    }

    @Test
    void interruptedProbeExpiresToSuspendedAndLateSuccessCannotClearIt() {
        service.recordProviderFailure(service.admit().leaseId(), quotaFailure(0.0));
        now.set(START.plusSeconds(1));
        EmbeddingQuotaAdmission probe = service.admit();
        now.set(START.plusSeconds(41)); // 30-second HTTP timeout plus 10-second lease margin.

        service.recordSuccess(probe.leaseId());
        EmbeddingQuotaStatus recovered = service.status();
        assertThat(recovered.state()).isEqualTo(EmbeddingQuotaState.SUSPENDED);
        assertThat(recovered.manualResumeRequired()).isTrue();
    }

    @Test
    void providerMetadataIsAllowlistedAndDoesNotPersistASecretLookingCode() {
        EmbeddingQuotaAdmission normal = service.admit();
        service.recordProviderFailure(normal.leaseId(),
                new EmbeddingProviderFailure("QUOTA_RATE_LIMIT", "AIzaSecretValue", 429, 10.0));
        String persistedCode = jdbc.queryForObject("""
                SELECT last_provider_code FROM embedding_quota_scopes
                 WHERE provider = 'quota-test' AND scope_id = 'default'
                """, String.class);
        assertThat(persistedCode).isEqualTo("UNKNOWN");
        assertThat(persistedCode).doesNotContain("AIzaSecretValue");
    }

    /** Story 0270 A5-D2: the configured agent may authorize the single probe only when allowed. */
    @Test
    void configuredAgentMayAuthorizeTheSingleProbeOnlyWhenAllowed() {
        service.recordProviderFailure(service.admit().leaseId(), quotaFailure(null));
        assertThat(service.status().manualResumeRequired()).isTrue();
        AuthenticatedPrincipal agent = new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "https://issuer.example");
        AuthenticatedPrincipal delegatedAgent = new AuthenticatedPrincipal(
                "opencode-agent", PrincipalKind.AI_AGENT, "https://issuer.example", "actor", "grant", "p", "s");

        assertThatThrownBy(() -> service.authorizeManualResume(agent, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> service.authorizeManualResume(
                agent, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, false))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> service.authorizeManualResume(
                delegatedAgent, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, true))
                .isInstanceOf(IllegalArgumentException.class);

        EmbeddingQuotaStatus authorized = service.authorizeManualResume(
                agent, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, true);

        assertThat(authorized.manualResumeAuthorized()).isTrue();
        assertThatThrownBy(() -> service.authorizeManualResume(
                agent, EmbeddingQuotaResumeReason.OPERATOR_REVIEWED, true)).isInstanceOf(IllegalStateException.class);
        EmbeddingQuotaAdmission probe = service.admit();
        assertThat(probe.kind()).isEqualTo(EmbeddingQuotaAdmissionKind.MANUAL_PROBE);
        assertThat(service.admit().admitted()).isFalse();
        service.recordSuccess(probe.leaseId());
        assertThat(service.status().state()).isEqualTo(EmbeddingQuotaState.AVAILABLE);
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM embedding_quota_scope_events
                 WHERE provider = 'quota-test' AND scope_id = 'default'
                   AND event_type = 'MANUAL_RESUME_AUTHORIZED' AND reason_code = 'AGENT_REQUEST'
                   AND actor_subject = 'opencode-agent' AND operator_reason = 'OPERATOR_REVIEWED'
                """, Integer.class)).isEqualTo(1);
    }

    private static EmbeddingProviderFailure quotaFailure(Double retryAfter) {
        return new EmbeddingProviderFailure(
                "QUOTA_RATE_LIMIT", "RESOURCE_EXHAUSTED", 429, retryAfter);
    }
}
