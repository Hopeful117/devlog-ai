package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse.Check;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanResponse;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanService;
import com.hopeful117.devlogai.retrieval.config.AdrIndexingTriggerProperties;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaState;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaStatus;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceProperties;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.time.Duration;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0270 AC3/AC4: each blocking check names itself; all-pass is READY. */
class AdrActivationReadinessServiceTest {

    private static final UUID PROJECT = UUID.randomUUID();
    private static final UUID SOURCE = UUID.randomUUID();
    private static final String REVISION = "f".repeat(40);
    private static final AuthenticatedPrincipal OWNER = new AuthenticatedPrincipal("owner", PrincipalKind.HUMAN, "test");
    private static final VectorSpaceProperties GEMINI_SPACE =
            new VectorSpaceProperties("gemini", "models/gemini-embedding-2", "asymmetric-search-text-v1");
    private static final EmbeddingConfigurationDescriptor GEMINI_DESCRIPTOR = new EmbeddingConfigurationDescriptor(
            "gemini", "gemini-embedding-2", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1", true);

    private AdrIndexingAdminService admin;
    private AdrIndexingPlanService plans;
    private EmbeddingConfigurationClient configuration;
    private EmbeddingQuotaScopeService quota;

    @BeforeEach
    void setUp() {
        admin = mock(AdrIndexingAdminService.class);
        plans = mock(AdrIndexingPlanService.class);
        configuration = mock(EmbeddingConfigurationClient.class);
        quota = mock(EmbeddingQuotaScopeService.class);
        when(admin.resolveTarget(any(), eq(OWNER), eq(PROJECT), eq(SOURCE), eq(false),
                eq(AdrIndexingAdminService.Access.READ))).thenReturn(
                new AdrIndexingAdminService.Target(Source.builder().id(SOURCE).type(SourceType.GIT_REPOSITORY)
                        .active(true).build(), REVISION));
        when(admin.triggerProperties()).thenReturn(new AdrIndexingTriggerProperties(false, false));
        when(configuration.describe()).thenReturn(Optional.of(GEMINI_DESCRIPTOR));
        when(quota.status()).thenReturn(quota("gemini", EmbeddingQuotaState.AVAILABLE));
        when(plans.planFor(DocumentCorpus.ADR, PROJECT, SOURCE, REVISION)).thenReturn(plan("WITHIN_BUDGET", List.of()));
    }

    private static EmbeddingQuotaStatus quota(String provider, EmbeddingQuotaState state) {
        return new EmbeddingQuotaStatus(provider, "free-project", state, null, null, null, false, false, 0,
                null, null, null, Instant.now());
    }

    private static AdrIndexingPlanResponse plan(String verdict, List<String> findings) {
        return new AdrIndexingPlanResponse(SOURCE, REVISION, "adr-markdown-v1", 85, 244, 14, 0, 244, true,
                32, 400, 400, verdict, null, "d".repeat(64), findings);
    }

    private AdrActivationReadinessResponse readiness(VectorSpaceProperties space, String model, boolean projectWide) {
        return new AdrActivationReadinessService(admin, plans, configuration,
                new VectorSpaceIdentityResolver(space),
                new EmbeddingClientProperties(Duration.ofSeconds(1), model), quota,
                new CorpusIndexingPolicy(false), projectWide, false)
                .check(OWNER, PROJECT, SOURCE);
    }

    private AdrActivationReadinessResponse ready() {
        return readiness(GEMINI_SPACE, "gemini-embedding-2", false);
    }

    private static List<String> failing(AdrActivationReadinessResponse response) {
        return response.checks().stream().filter(check -> check.blocking() && !check.passed()).map(Check::id).toList();
    }

    @Test
    void allChecksPassingIsReadyAndReportsThePlan() {
        var response = ready();

        assertThat(response.status()).isEqualTo(AdrActivationReadinessResponse.Status.READY);
        assertThat(failing(response)).isEmpty();
        assertThat(response.plan().providerCalls()).isEqualTo(244);
    }

    @Test
    void unconfiguredVectorSpaceBlocks() {
        var response = readiness(new VectorSpaceProperties(null, null, null), "gemini-embedding-2", false);

        assertThat(response.status()).isEqualTo(AdrActivationReadinessResponse.Status.BLOCKED);
        assertThat(failing(response)).contains("VECTOR_SPACE_CONFIGURED", "AI_ENGINE_MATCHES_VECTOR_SPACE");
    }

    @Test
    void descriptorMismatchOrUnavailabilityBlocks() {
        when(configuration.describe()).thenReturn(Optional.of(new EmbeddingConfigurationDescriptor(
                "openai", null, null, 1536, "default-v1", true)));
        assertThat(failing(ready())).contains("AI_ENGINE_MATCHES_VECTOR_SPACE", "REQUESTED_MODEL_SUPPORTED");

        when(configuration.describe()).thenReturn(Optional.empty());
        assertThat(failing(ready())).contains("AI_ENGINE_DESCRIPTOR_AVAILABLE", "AI_ENGINE_CREDENTIAL_CONFIGURED");
    }

    @Test
    void missingCredentialBlocks() {
        when(configuration.describe()).thenReturn(Optional.of(new EmbeddingConfigurationDescriptor(
                "gemini", "gemini-embedding-2", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1", false)));

        assertThat(failing(ready())).containsExactly("AI_ENGINE_CREDENTIAL_CONFIGURED");
    }

    @Test
    void wrongRequestedModelBlocks() {
        assertThat(failing(readiness(GEMINI_SPACE, "text-embedding-3-small", false)))
                .containsExactly("REQUESTED_MODEL_SUPPORTED");
    }

    @Test
    void projectWideSemanticChannelBlocks() {
        assertThat(failing(readiness(GEMINI_SPACE, "gemini-embedding-2", true)))
                .containsExactly("PROJECT_WIDE_SEMANTIC_DISABLED");
    }

    @Test
    void suspendedOrForeignQuotaScopeBlocks() {
        when(quota.status()).thenReturn(quota("gemini", EmbeddingQuotaState.SUSPENDED));
        assertThat(failing(ready())).containsExactly("QUOTA_SCOPE_AVAILABLE");

        when(quota.status()).thenReturn(quota("configured", EmbeddingQuotaState.AVAILABLE));
        assertThat(failing(ready())).containsExactly("QUOTA_SCOPE_AVAILABLE");
    }

    @Test
    void overBudgetPlanBlocks() {
        when(plans.planFor(DocumentCorpus.ADR, PROJECT, SOURCE, REVISION)).thenReturn(plan("CHUNK_BUDGET_EXCEEDED", List.of()));

        assertThat(failing(ready())).containsExactly("PLAN_WITHIN_BUDGET");
    }

    @Test
    void contentGuardFindingBlocksWithSafeDetail() {
        when(plans.planFor(DocumentCorpus.ADR, PROJECT, SOURCE, REVISION))
                .thenReturn(plan("CONTENT_GUARD_BLOCKED", List.of("ADR-042#0 EMAIL")));

        var response = ready();

        assertThat(failing(response)).containsExactly("CONTENT_GUARD_CLEAR");
        assertThat(response.checks()).filteredOn(check -> check.id().equals("CONTENT_GUARD_CLEAR"))
                .extracting(Check::detail).containsExactly("ADR-042#0 EMAIL");
    }

    @Test
    void unavailableInventoryBlocksPlanChecks() {
        when(plans.planFor(eq(DocumentCorpus.ADR), any(), any(), any())).thenThrow(new IllegalStateException("mirror missing"));

        assertThat(failing(ready())).contains("CONTENT_GUARD_CLEAR", "PLAN_WITHIN_BUDGET");
    }

    @Test
    void flagsAreReportedButNeverBlock() {
        assertThat(ready().checks()).filteredOn(check -> check.id().equals("ADR_FLAGS"))
                .allSatisfy(check -> assertThat(check.blocking()).isFalse());
    }

    /** Story 0313: the plan stays readable while Story indexing is disabled, but nothing is READY. */
    @Test
    void storyReadinessReportsItsPlanAndFlagsWhileDisabled() {
        when(plans.planFor(DocumentCorpus.ENGINEERING_STORY, PROJECT, SOURCE, REVISION))
                .thenReturn(plan("WITHIN_BUDGET", List.of()));

        for (boolean enabled : List.of(false, true)) {
            var response = new AdrActivationReadinessService(admin, plans, configuration,
                    new VectorSpaceIdentityResolver(GEMINI_SPACE),
                    new EmbeddingClientProperties(Duration.ofSeconds(1), "gemini-embedding-2"), quota,
                    new CorpusIndexingPolicy(enabled), false, true)
                    .check(DocumentCorpus.ENGINEERING_STORY, OWNER, PROJECT, SOURCE);

            assertThat(failing(response)).isEqualTo(enabled ? List.of() : List.of("CORPUS_INDEXABLE"));
            assertThat(response.plan().providerCalls()).isEqualTo(244);
            assertThat(response.checks()).extracting(Check::id)
                    .contains("STORY_FLAGS", "TRANSMISSION_AUTHORIZATION").doesNotContain("ADR_FLAGS");
            assertThat(response.checks()).filteredOn(check -> check.id().equals("STORY_FLAGS"))
                    .allSatisfy(check -> assertThat(check.detail()).contains("story-indexing.enabled=" + enabled));
        }
    }

    @Test
    void readinessHasNoEmbeddingClientDependency() {
        assertThat(Arrays.stream(AdrActivationReadinessService.class.getDeclaredFields()).map(Field::getType))
                .noneMatch(type -> type.getName().endsWith(".EmbeddingClient")
                        || type.getName().endsWith("RestEmbeddingClient"));
    }
}
