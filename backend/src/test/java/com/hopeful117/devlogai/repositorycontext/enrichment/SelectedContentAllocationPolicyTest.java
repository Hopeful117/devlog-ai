package com.hopeful117.devlogai.repositorycontext.enrichment;

import java.text.Normalizer;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceSymbols;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SelectedContentAllocationPolicyTest {
    private final SelectedContentAllocationPolicy policy =
            new SelectedContentAllocationPolicy();

    @Test
    void usesTypedMatchStrengthBeforeAlphabeticalReference() {
        RepositoryEvidence distractor = evidence(
                "file:aaa/Distractor.java", 49, 125, 125);
        RepositoryEvidence central = evidence(
                "file:zzz/SelectedContentPolicy.java", 49, 225, 200);

        List<SelectedContentAllocationPolicy.Allocation> result =
                policy.allocate(List.of(distractor, central));

        assertEquals(central.reference(), result.getFirst().evidence().reference());
        assertEquals(1, result.getFirst().rank());
        assertEquals(List.of("FINAL_SCORE=49", "SEMANTIC_MATCH_STRENGTH=225",
                "GUIDANCE_MATCH_STRENGTH=200"), result.getFirst().reasons());
    }

    @Test
    void remainsStableWhenWeakerDistractorsAreRenamedOrReordered() {
        RepositoryEvidence central = evidence(
                "file:mmm/Central.java", 49, 200, 175);
        List<String> first = policy.allocate(List.of(
                        evidence("file:aaa/First.java", 49, 100, 100), central,
                        evidence("file:zzz/Last.java", 49, 125, 100)))
                .stream().map(value -> value.evidence().reference()).toList();
        List<String> renamed = policy.allocate(List.of(
                        evidence("file:000/Renamed.java", 49, 125, 100),
                        evidence("file:yyy/Other.java", 49, 100, 100), central))
                .stream().map(value -> value.evidence().reference()).toList();

        assertEquals(central.reference(), first.getFirst());
        assertEquals(central.reference(), renamed.getFirst());
    }

    @Test
    void usesReferenceOnlyWhenAllMeaningfulSignalsTie() {
        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(List.of(
                evidence("file:z.java", 49, 100, 75),
                evidence("file:a.java", 49, 100, 75)));

        assertEquals("file:a.java", result.getFirst().evidence().reference());
    }

    @Test
    void requestedFileReceivesFirstContentAllocation() {
        RepositoryEvidence requested = evidence("docker-compose.yml", 10, 0, 0);
        RepositoryEvidence ordinary = evidence("application.yml", 99, 100, 100);

        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(
                List.of(ordinary, requested), List.of("docker-compose.yml"));

        assertEquals("docker-compose.yml", result.getFirst().evidence().reference());
        assertEquals(1, result.getFirst().rank());
    }

    @Test
    void questionCoverageSelectsComplementaryFilesAheadOfLexicalDistractors() {
        RepositoryEvidence uriFactoryTest = evidence(
                "file:backend/src/test/java/EngineeringStoryContext/DevlogResourceUriFactoryTest.java",
                "TEST_FILE", "EngineeringStoryContext DevlogResourceUriFactoryTest",
                90, 90, 90);
        RepositoryEvidence legacyContextTest = evidence(
                "file:backend/src/test/java/EngineeringStoryContext/EngineeringStoryContextControllerWebMvcTest.java",
                "TEST_FILE", "EngineeringStoryContextControllerWebMvcTest", 90, 90, 90);
        RepositoryEvidence orchestration = evidence(
                "file:backend/src/main/java/StoryContextInvestigationActionService.java",
                "SOURCE_FILE", "StoryContextInvestigationActionService orchestration",
                65, 55, 50);
        RepositoryEvidence entryPoint = evidence(
                "file:backend/src/main/java/StoryContextInvestigationActionController.java",
                "SOURCE_FILE", "StoryContextInvestigationActionController endpoint",
                62, 50, 45);
        RepositoryEvidence contract = evidence(
                "file:backend/src/main/java/InvestigationActionRequest.java",
                "SOURCE_FILE", "InvestigationActionRequest request", 60, 48, 40);
        RepositoryEvidence integrationTest = evidence(
                "file:backend/src/test/java/InvestigationActionFlowIntegrationTest.java",
                "TEST_FILE", "InvestigationActionFlowIntegrationTest integration",
                58, 45, 35);

        List<SelectedContentAllocationPolicy.Allocation> allocations = policy.allocate(
                List.of(uriFactoryTest, legacyContextTest, orchestration, entryPoint,
                        contract, integrationTest),
                request("engineering story context investigation action orchestration "
                        + "endpoint request integration", 30));

        assertEquals(orchestration.reference(),
                allocations.getFirst().evidence().reference());
        assertEquals(entryPoint.reference(),
                allocations.get(1).evidence().reference());
        assertEquals(contract.reference(), allocations.get(2).evidence().reference());
        assertTrue(allocations.getFirst().reasons().stream()
                .anyMatch(reason -> reason.startsWith("MARGINAL_QUERY_TERMS=")));
        assertEquals(6, allocations.size());
    }

    @Test
    void relevantTestCanOutrankLessRelevantSourceWithoutKindQuota() {
        RepositoryEvidence weakSource = evidence(
                "file:src/main/java/Flow.java", "SOURCE_FILE", "Flow", 99, 0, 0);
        RepositoryEvidence relevantTest = evidence(
                "file:src/test/java/AuthorizationBoundaryTest.java", "TEST_FILE",
                "AuthorizationBoundaryTest", 30, 20, 0);

        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(
                List.of(weakSource, relevantTest),
                request("authorization boundary test"));

        assertEquals(relevantTest.reference(), result.getFirst().evidence().reference());
        assertEquals(weakSource.reference(), result.get(1).evidence().reference());
    }

    @Test
    void existingExtractedSymbolsCanSurfaceQuestionRelevantEvidence() {
        RepositoryEvidence genericSource = evidence(
                "file:src/main/java/Flow.java", "SOURCE_FILE", "Flow", 99, 0, 0);
        RepositoryEvidence symbolRelevantTest = evidence(
                "file:src/test/java/InvariantSpec.java", "TEST_FILE",
                "InvariantSpec", 20, 0, 0).withSymbols(new RepositoryEvidenceSymbols(
                RepositoryEvidenceSymbols.Status.EXTRACTED, null, "java-declarations",
                "v1", "java-declarations", "v1", "revision", 1, List.of(),
                false, 1, 1, List.of(new RepositoryEvidenceSymbols.JavaDeclaration(
                RepositoryEvidenceSymbols.Kind.METHOD, "rejectUnauthorizedAction",
                "InvariantSpec", List.of(), "void", List.of(), List.of(),
                new RepositoryEvidenceSymbols.SourceLocation(1, 1, 3, 1)))));

        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(
                List.of(genericSource, symbolRelevantTest), request("unauthorized action"));

        assertEquals(symbolRelevantTest.reference(), result.getFirst().evidence().reference());
        assertTrue(result.getFirst().reasons().stream()
                .anyMatch(reason -> reason.contains("MARGINAL_QUERY_TERMS=action,unauthorized")));
    }

    @Test
    void noDiscriminatingQuestionTermsFallsBackToExistingRankOrder() {
        RepositoryEvidence lower = evidence("file:z.java", "SOURCE_FILE",
                "same", 20, 0, 0);
        RepositoryEvidence higher = evidence("file:a.java", "SOURCE_FILE",
                "same", 80, 0, 0);

        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(
                List.of(lower, higher), request("unmatched vocabulary"));

        assertEquals(higher.reference(), result.getFirst().evidence().reference());
    }

    private RepositoryEvidence evidence(
            String reference,
            int finalScore,
            int semanticStrength,
            int guidanceStrength
    ) {
        EvidenceScore score = new EvidenceScore("test", Map.of(), Map.of(), finalScore,
                List.of(), new EvidenceScore.MatchStrength(
                        semanticStrength, guidanceStrength));
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                "SOURCE_FILE", reference, reference, Instant.EPOCH, score,
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                "REPOSITORY_STRUCTURE", "repository", reference, reference),
                Map.of(), 10, List.of());
    }

    private RepositoryEvidence evidence(
            String reference,
            String kind,
            String summary,
            int finalScore,
            int semanticStrength,
            int guidanceStrength
    ) {
        EvidenceScore score = new EvidenceScore("test", Map.of(), Map.of(), finalScore,
                List.of(), new EvidenceScore.MatchStrength(
                        semanticStrength, guidanceStrength));
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                kind, reference, summary, Instant.EPOCH, score,
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                "REPOSITORY_STRUCTURE", "repository",
                reference.replace("file:", ""), reference),
                Map.of(), 10, List.of());
    }

    private ContextRequest request(String objective) {
        return request(objective, 75);
    }

    private ContextRequest request(String objective, int maximumCommonTermPercentage) {
        EvidencePrecisionPolicy precision = new EvidencePrecisionPolicy(
                "fixture-precision", "v1", maximumCommonTermPercentage,
                0, 100, 100, 101);
        var profile = new ContextProfileDefinition("technical-question",
                ContextProfile.ENGINEERING_STORY, "v1", Map.of(),
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1, 100, precision);
        var plan = new ContextPlan("fixture-plan", List.of(profile), Map.of(),
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1,
                precision, List.of());
        var intent = new IntentDefinition("engineering-story-context-analysis",
                "v1", objective, List.of(), List.of(), Map.of(), "fixture");
        return new ContextRequest(null, intent,
                new UserGuidance(objective, null, null, null, null, List.of()),
                List.of(), plan,
                new com.hopeful117.devlogai.repositorycontext.RepositoryContext.ContextBudget(
                        60, 500, 20, 12_000));
    }

    @Test
    void anAccentedWordGivesNoCoverageToAFileSharingOnlyAFragment() {
        RepositoryEvidence fragment = evidence(
                "file:src/CommitDiffTest.java", "TEST_FILE", "CommitDiffTest", 10, 0, 0);
        RepositoryEvidence decomposed = evidence("file:docs/releves.md", "DOCUMENT",
                Normalizer.normalize("Quand un relevé diffère", Normalizer.Form.NFD), 5, 0, 0);
        RepositoryEvidence stronger = evidence(
                "file:src/Other.java", "SOURCE_FILE", "Other", 50, 0, 0);

        List<SelectedContentAllocationPolicy.Allocation> result = policy.allocate(
                List.of(fragment, stronger, decomposed), request("Quel relevé diffère ?", 75));

        assertEquals(List.of(decomposed.reference(), stronger.reference(), fragment.reference()),
                result.stream().map(value -> value.evidence().reference()).toList());
        assertTrue(result.getFirst().reasons().contains("MARGINAL_QUERY_TERMS=diffère,relevé"));
    }
}
