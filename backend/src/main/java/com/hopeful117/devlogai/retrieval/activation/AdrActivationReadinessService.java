package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse.Check;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkPlan;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanResponse;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanService;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaState;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentity;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * Story 0270 D5: read-only activation readiness for Gemini-backed ADR indexing.
 *
 * <p>Reads the AI Engine descriptor (no provider call), Core configuration, the
 * quota scope state and the 0269 dry-run plan with the content guard. It has
 * no dependency on the embedding client, so it can never call or bill a
 * provider. It is informative: the hard guards remain the 0268 identity checks,
 * the 0269 budgets and the 0270 content guard.
 */
@Service
public class AdrActivationReadinessService {

    private final AdrIndexingAdminService adminService;
    private final AdrIndexingPlanService planService;
    private final EmbeddingConfigurationClient configurationClient;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final EmbeddingClientProperties embeddingProperties;
    private final EmbeddingQuotaScopeService quotaService;
    private final CorpusIndexingPolicy corpusPolicy;
    private final boolean projectWideSemanticEnabled;
    private final boolean adrSemanticEnabled;

    @Value("${devlog.retrieval.story-lexical.enabled:false}")
    private boolean storyLexicalEnabled;

    @Value("${devlog.retrieval.story-semantic.enabled:false}")
    private boolean storySemanticEnabled;

    public AdrActivationReadinessService(
            AdrIndexingAdminService adminService,
            AdrIndexingPlanService planService,
            EmbeddingConfigurationClient configurationClient,
            VectorSpaceIdentityResolver vectorSpaceResolver,
            EmbeddingClientProperties embeddingProperties,
            EmbeddingQuotaScopeService quotaService,
            CorpusIndexingPolicy corpusPolicy,
            @Value("${devlog.retrieval.semantic.enabled:false}") boolean projectWideSemanticEnabled,
            @Value("${devlog.retrieval.adr-semantic.enabled:false}") boolean adrSemanticEnabled) {
        this.adminService = adminService;
        this.planService = planService;
        this.configurationClient = configurationClient;
        this.vectorSpaceResolver = vectorSpaceResolver;
        this.embeddingProperties = embeddingProperties;
        this.quotaService = quotaService;
        this.corpusPolicy = corpusPolicy;
        this.projectWideSemanticEnabled = projectWideSemanticEnabled;
        this.adrSemanticEnabled = adrSemanticEnabled;
    }

    public AdrActivationReadinessResponse check(AuthenticatedPrincipal principal, UUID projectId, UUID sourceId) {
        return check(DocumentCorpus.ADR, principal, projectId, sourceId);
    }

    /** Story 0312: the ADR checks are unchanged; a corpus that is not indexable is never READY. */
    public AdrActivationReadinessResponse check(DocumentCorpus corpus, AuthenticatedPrincipal principal,
            UUID projectId, UUID sourceId) {
        var target = adminService.resolveTarget(corpus, principal, projectId, sourceId, false,
                AdrIndexingAdminService.Access.READ);
        List<Check> checks = new ArrayList<>();

        Optional<VectorSpaceIdentity> expected = vectorSpaceResolver.expected();
        checks.add(new Check("VECTOR_SPACE_CONFIGURED", expected.isPresent(), true,
                expected.map(VectorSpaceIdentity::canonicalKey)
                        .orElse("devlog.retrieval.embedding.space.* is incomplete")));

        Optional<EmbeddingConfigurationDescriptor> descriptor = configurationClient.describe();
        checks.add(new Check("AI_ENGINE_DESCRIPTOR_AVAILABLE", descriptor.isPresent(), true,
                descriptor.isPresent() ? "configured_provider=" + descriptor.get().configuredProvider()
                        : "GET /api/v1/embeddings/configuration failed"));
        checks.add(descriptorMatches(expected, descriptor));
        checks.add(new Check("AI_ENGINE_CREDENTIAL_CONFIGURED",
                descriptor.map(EmbeddingConfigurationDescriptor::credentialConfigured).orElse(false), true,
                "credential presence only; the value is never read"));
        String requestedModel = embeddingProperties.defaultModel();
        String supported = descriptor.map(EmbeddingConfigurationDescriptor::requestedModel).orElse(null);
        checks.add(new Check("REQUESTED_MODEL_SUPPORTED", requestedModel != null && requestedModel.equals(supported),
                true, "core=" + requestedModel + " ai-engine=" + supported));

        checks.add(new Check("PROJECT_WIDE_SEMANTIC_DISABLED", !projectWideSemanticEnabled, true,
                "devlog.retrieval.semantic.enabled=" + projectWideSemanticEnabled
                        + " (gates project-wide indexing and querying; this Epic is ADR-only)"));

        var quota = quotaService.status();
        boolean quotaAvailable = quota != null && quota.state() == EmbeddingQuotaState.AVAILABLE;
        boolean quotaProviderMatches = quota != null && expected.isPresent()
                && expected.get().provider().equalsIgnoreCase(quota.provider());
        checks.add(new Check("QUOTA_SCOPE_AVAILABLE", quotaAvailable && quotaProviderMatches, true,
                quota == null ? "no quota scope status"
                        : "provider=" + quota.provider() + " scope=" + quota.scopeId() + " state=" + quota.state()));

        AdrIndexingPlanResponse plan = null;
        String planFailure = null;
        try {
            plan = planService.planFor(corpus, projectId, target.source().getId(), target.revision());
        } catch (RuntimeException failure) {
            planFailure = corpus.reasonPrefix() + " inventory unavailable: " + failure.getClass().getSimpleName();
        }
        boolean guardClear = plan != null && plan.contentGuardFindings().isEmpty();
        checks.add(new Check("CONTENT_GUARD_CLEAR", guardClear, true,
                plan == null ? planFailure : plan.contentGuardFindings().isEmpty() ? "no findings"
                        : String.join(", ", plan.contentGuardFindings())));
        boolean withinBudget = plan != null
                && !DocumentChunkPlan.Verdict.CHUNK_BUDGET_EXCEEDED.name().equals(plan.budgetVerdict());
        checks.add(new Check("PLAN_WITHIN_BUDGET", withinBudget, true,
                plan == null ? planFailure : "chunks=" + plan.totalChunks() + " providerCalls="
                        + plan.providerCalls() + " verdict=" + plan.budgetVerdict()));

        if (corpus != DocumentCorpus.ADR) {
            checks.add(new Check("CORPUS_INDEXABLE", corpusPolicy.indexable().contains(corpus), true,
                    "corpus=" + corpus.name()));
        }
        if (corpus == DocumentCorpus.ADR) {
            var trigger = adminService.triggerProperties();
            checks.add(new Check("ADR_FLAGS", true, false,
                    "adr-indexing.enabled=" + trigger.enabled()
                            + " admin-trigger-enabled=" + trigger.adminTriggerEnabled()
                            + " adr-semantic.enabled=" + adrSemanticEnabled));
        } else {
            checks.add(new Check("STORY_FLAGS", true, false,
                    "story-indexing.enabled=" + corpusPolicy.indexable().contains(corpus)
                            + " story-lexical.enabled=" + storyLexicalEnabled
                            + " story-semantic.enabled=" + storySemanticEnabled
                            + " (semantic search needs both)"));
            checks.add(new Check("TRANSMISSION_AUTHORIZATION", true, false,
                    "not verifiable by software: ADR-080 D20 requires a recorded human authorization before "
                            + "Stories are sent to a provider; the ADR authorization does not cover them"));
        }

        boolean ready = checks.stream().filter(Check::blocking).allMatch(Check::passed);
        return new AdrActivationReadinessResponse(
                ready ? AdrActivationReadinessResponse.Status.READY : AdrActivationReadinessResponse.Status.BLOCKED,
                List.copyOf(checks), plan);
    }

    private static Check descriptorMatches(Optional<VectorSpaceIdentity> expected,
            Optional<EmbeddingConfigurationDescriptor> descriptor) {
        if (expected.isEmpty() || descriptor.isEmpty()) {
            return new Check("AI_ENGINE_MATCHES_VECTOR_SPACE", false, true,
                    "requires both a configured space and the AI Engine descriptor");
        }
        var space = expected.get();
        var reported = descriptor.get();
        Optional<VectorSpaceIdentity> observed;
        try {
            observed = Optional.of(VectorSpaceIdentity.cosine(reported.configuredProvider(),
                    reported.resolvedModel(), reported.dimensions() == null ? 0 : reported.dimensions(),
                    reported.vectorSpaceProfile()));
        } catch (RuntimeException incomplete) {
            observed = Optional.empty();
        }
        boolean matches = observed.isPresent() && observed.get().equals(space);
        return new Check("AI_ENGINE_MATCHES_VECTOR_SPACE", matches, true,
                "expected=" + space.canonicalKey() + " reported="
                        + observed.map(VectorSpaceIdentity::canonicalKey).orElse("<incomplete>"));
    }
}
