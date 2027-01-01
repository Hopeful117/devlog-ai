package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.aicatalog.service.AiProviderCatalogService;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class StoryContextBudgetPreflightTest {
    private final StoryContextBudgetPreflight preflight = new StoryContextBudgetPreflight(
            new AiProviderCatalogService(), new ObjectMapper(), StoryContextTestPolicy.resolver(),
            new StoryContextOutputTokenCeiling("32768"));

    @Test
    void acceptsDocumentedModelCapacity() {
        var result = preflight.check(prompt("openai", "gpt-5.6-luna", Map.of("context", "small"),
                Map.of("maxOutputTokens", 4_096)));

        assertTrue(result.accepted());
        assertEquals("AUTHORIZED", result.outcome());
        assertEquals(922_000, result.capacity());
        assertTrue(result.inputEstimate() > 0);
    }

    @Test
    void resolvesEngineChatGptProviderToCatalogCapacity() {
        var result = preflight.check(prompt("chatgpt", "gpt-5.6-luna", Map.of(),
                Map.of("maxOutputTokens", 4_096)));

        assertTrue(result.accepted());
        assertEquals(272_000, result.capacity());
    }

    @Test
    void scalesTheInputEstimateByTheMeasuredSafetyFactor() {
        assertEquals(6_556, StoryContextBudgetPreflight.estimateInputTokens(1));
        // Task 435977c4: the unscaled estimate was 72,905 and the provider counted 98,526.
        assertEquals(116_648, StoryContextBudgetPreflight.estimateInputTokens(275_236));
    }

    @Test
    void rejectsAPromptAboveTheModelInputLimitBeforeProviderInvocation() {
        // 660,000 characters stay under 272,000 tokens unscaled, not once the safety factor applies.
        var result = preflight.check(prompt("chatgpt", "gpt-5.6-luna",
                Map.of("context", "x".repeat(660_000)), Map.of()));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_OUTPUT_ALLOWANCE_INSUFFICIENT", result.code());
        assertTrue(result.inputEstimate() < result.capacity());
    }

    @Test
    void recordsCoreProjectionReductionWithoutCreatingAnotherSelection() {
        var projection = Map.of(
                "accounting", Map.of("truncated", true),
                "context", "already-authorized");

        var result = preflight.check(prompt("openai", "gpt-5.6-luna", projection,
                Map.of("maxOutputTokens", 4_096)));

        assertTrue(result.accepted());
        assertEquals("PROJECTION_REDUCED", result.outcome());
    }

    @Test
    void rejectsOutputAllowanceBeforeProviderInvocation() {
        var constrained = new StoryContextBudgetPreflight(new AiProviderCatalogService() {
            @Override
            public Integer contextCapacityTokens(String providerId, String modelIdentifier) {
                return 10_000;
            }
        }, new ObjectMapper(), StoryContextTestPolicy.resolver(),
                new StoryContextOutputTokenCeiling("32768"));
        var result = constrained.check(prompt(
                "openai", "gpt-5.6-luna", Map.of("context", "x"), Map.of("maxOutputTokens", 6_000)));

        assertTrue(!result.accepted());
         assertEquals("BUDGET_OUTPUT_ALLOWANCE_INSUFFICIENT", result.code());
        assertEquals("REJECTED", result.outcome());
    }

    @Test
    void rejectsUnknownModelCapacityBeforeProviderInvocation() {
        var result = preflight.check(prompt("openrouter", "provider/model", Map.of(), Map.of()));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_CAPACITY_UNKNOWN", result.code());
    }

    @Test
    void derivesMissingOutputAllowanceFromTheCorePolicy() {
        var result = preflight.check(prompt("openai", "gpt-5.6-luna", Map.of(), Map.of()));

        assertTrue(result.accepted());
        assertEquals(6_000, result.outputLimit());
        assertEquals("CORE_POLICY", result.outputLimitSource());
        assertEquals(Map.of("maxOutputTokens", 6_000), result.effectiveParameters());
    }

    @Test
    void derivesRaisedOutputAllowanceForReducedProjection() {
        Map<String, Object> projection = Map.of("accounting", Map.of("truncated", true));

        var result = preflight.check(prompt("openai", "gpt-5.6-luna", projection, Map.of()));

        assertTrue(result.accepted());
        assertEquals("PROJECTION_REDUCED", result.outcome());
        assertEquals(8_192, result.outputLimit());
        assertEquals(Map.of("maxOutputTokens", 8_192), result.effectiveParameters());
    }

    @Test
    void rejectsInvalidOutputAllowanceWithoutUsingTheDefault() {
        var result = preflight.check(prompt(
                "openai", "gpt-5.6-luna", Map.of(), Map.of("maxOutputTokens", 12.5)));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_OUTPUT_ALLOWANCE_INVALID", result.code());
        assertEquals("REJECTED", result.outcome());
    }

    @Test
    void rejectsIntegralFloatingPointOutputAllowance() {
        var result = preflight.check(prompt(
                "openai", "gpt-5.6-luna", Map.of(), Map.of("maxOutputTokens", 4_096.0)));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_OUTPUT_ALLOWANCE_INVALID", result.code());
    }

    @Test
    void rejectsComplexStoryContextBelowCompletionAllowanceBeforeProviderInvocation() {
        var result = preflight.check(prompt(
                "openai", "gpt-5.6-luna", Map.of(), Map.of("maxOutputTokens", 2_000),
                Map.of("requiredAnalysisFields", List.of(
                        "objectiveUnderstanding", "architectureFindings", "decisionFindings",
                        "evidenceFindings", "historicalContext", "constraintFindings",
                        "impactedComponentFindings", "uncertainties", "missingInformation",
                        "implementationQuestions", "implementationPreparation", "confidence"))));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_COMPLETION_ALLOWANCE_INSUFFICIENT", result.code());
        assertEquals(8_192, result.requiredOutputLimit());
    }

    @Test
    void operationalCeilingCapsCorePolicyBeforeAuthorization() {
        var bounded = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "2500");

        var result = bounded.check(prompt("openai", "gpt-5.6-luna",
                Map.of("accounting", Map.of("truncated", true)),
                Map.of("maxOutputTokens", 8_192)));

        assertTrue(result.accepted());
        assertEquals(2_500, result.outputLimit());
        assertEquals(Map.of("maxOutputTokens", 2_500), result.effectiveParameters());
        assertEquals("CORE_POLICY_CAPPED_BY_OPERATIONAL_CEILING", result.outputLimitSource());
    }

    @Test
    void default2500CeilingAllowsReducedPolicyWithoutExceedingTheCeiling() {
        var defaultBounded = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "2500");
        Map<String, Object> reducedProjection =
                Map.of("accounting", Map.of("truncated", true));

        var result = defaultBounded.check(prompt("openai", "gpt-5.6-luna",
                reducedProjection, Map.of()));

        assertTrue(result.accepted());
        assertEquals(2_048, result.requiredOutputLimit());
        assertEquals(2_500, result.outputLimit());
        assertEquals(Map.of("maxOutputTokens", 2_500), result.effectiveParameters());
        assertEquals("CORE_POLICY_CAPPED_BY_OPERATIONAL_CEILING", result.outputLimitSource());
    }

    @Test
    void lowerCorePolicyWinsOverOperationalCeiling() {
        var bounded = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "8000");

        var result = bounded.check(prompt("openai", "gpt-5.6-luna", Map.of(),
                Map.of("maxOutputTokens", 10_000)));

        assertTrue(result.accepted());
        assertEquals(6_000, result.outputLimit());
        assertEquals("CORE_POLICY", result.outputLimitSource());
    }

    @Test
    void operationSpecificAllowanceWinsWhenItIsMostRestrictive() {
        var bounded = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "4000");

        var result = bounded.check(prompt("openai", "gpt-5.6-luna",
                Map.of("accounting", Map.of("truncated", true)),
                Map.of("maxOutputTokens", 3_000)));

        assertTrue(result.accepted());
        assertEquals(3_000, result.outputLimit());
        assertEquals("CORE_POLICY_CAPPED_BY_OPERATION", result.outputLimitSource());
    }

    @Test
    void missingOrInvalidOperationalCeilingFailsClosed() {
        var missing = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "");
        var invalid = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "not-a-number");

        var missingResult = missing.check(prompt("openai", "gpt-5.6-luna", Map.of(), Map.of()));
        var invalidResult = invalid.check(prompt("openai", "gpt-5.6-luna", Map.of(), Map.of()));

        assertEquals("BUDGET_OPERATIONAL_OUTPUT_LIMIT_MISSING", missingResult.code());
        assertEquals("BUDGET_OPERATIONAL_OUTPUT_LIMIT_INVALID", invalidResult.code());
    }

    @Test
    void operationalCeilingBelowPolicyMinimumIsAnExplicitRejection() {
        var bounded = preflight(new AiProviderCatalogService(),
                StoryContextTestPolicy.resolver(), "2000");

        var result = bounded.check(prompt("openai", "gpt-5.6-luna", Map.of(), Map.of()));

        assertTrue(!result.accepted());
        assertEquals("BUDGET_COMPLETION_ALLOWANCE_INSUFFICIENT", result.code());
        assertEquals(2_000, result.outputLimit());
        assertEquals("EFFECTIVE_LIMIT", result.outputLimitSource());
    }

    private static StoryContextBudgetPreflight preflight(
            AiProviderCatalogService catalog,
            com.hopeful117.devlogai.storycontextanalysis.policy.StoryContextCompletionPolicyResolver resolver,
            String ceiling) {
        return new StoryContextBudgetPreflight(catalog, new ObjectMapper(), resolver,
                new StoryContextOutputTokenCeiling(ceiling));
    }

    private static PromptRequest prompt(String provider, String model,
                                        Map<String, Object> projection, Map<String, Object> parameters) {
        return prompt(provider, model, projection, parameters, Map.of("type", "object"));
    }

    private static PromptRequest prompt(String provider, String model,
                                        Map<String, Object> projection, Map<String, Object> parameters,
                                        Map<String, Object> outputSchema) {
        IntentDefinition intent = new IntentDefinition(
                "engineering-story-context-analysis", "v1", "Analyze context", List.of(),
                List.of(), outputSchema, "story-context-analysis-prompt-v1");
        return new PromptRequest(
                UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
                AiTaskType.STORY_CONTEXT_ANALYSIS, intent, null, projection, intent.outputSchema(),
                Map.of(), Map.of(), "a".repeat(64), null, "b".repeat(64), null, provider, model, parameters);
    }
}
