package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class StoryContextResultValidatorTest {
    private static final EvidenceRef EVIDENCE = new EvidenceRef("docker-compose.yml", "docker-compose.yml");

    @Test
    void acceptsGroundedImplementationPreparation() {
        var preparation = new StoryContextAnalysisResult.ImplementationPreparation(
                List.of(new StoryContextAnalysisResult.ImplementationFile(
                        "docker-compose.yml", "Owns the service dependency", List.of(EVIDENCE))),
                List.of(),
                List.of(new StoryContextAnalysisResult.ImplementationTestPlanItem(
                        "compose configuration", "Verify the declared dependency", List.of(EVIDENCE))));

        assertDoesNotThrow(() -> StoryContextResultValidator.validateImplementationPreparation(
                preparation, Set.of("docker-compose.yml")));
    }

    @Test
    void acceptsGroundedObjectiveUnderstanding() {
        var grounding = new StoryContextAnalysisResult.GroundingMetadata(
                List.of(EVIDENCE), "FACTUAL_EXTRACTION", true,
                StoryContextAnalysisResult.RelationType.EXPLICIT);
        var objective = new StoryContextAnalysisResult.ObjectiveUnderstanding(
                "The deployment declares the service dependency", List.of(), List.of(), List.of(), grounding);

        assertDoesNotThrow(() -> StoryContextResultValidator.validateObjectiveUnderstanding(
                objective, Set.of("docker-compose.yml")));
    }

    @Test
    void rejectsUngroundedObjectiveUnderstanding() {
        var grounding = new StoryContextAnalysisResult.GroundingMetadata(
                List.of(), "FACTUAL_EXTRACTION", false, null);
        var objective = new StoryContextAnalysisResult.ObjectiveUnderstanding(
                "The deployment declares the service dependency", List.of(), List.of(), List.of(), grounding);

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateObjectiveUnderstanding(
                objective, Set.of("docker-compose.yml")));
    }

    @Test
    void rejectsObjectiveSummaryWithoutGroundingMetadata() {
        var objective = new StoryContextAnalysisResult.ObjectiveUnderstanding(
                "The deployment declares the service dependency", List.of(), List.of(), List.of(), null);

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateObjectiveUnderstanding(
                objective, Set.of("docker-compose.yml")));
    }

    @Test
    void rejectsUnauthorizedObjectiveUnderstandingEvidence() {
        var grounding = new StoryContextAnalysisResult.GroundingMetadata(
                List.of(EVIDENCE), "FACTUAL_EXTRACTION", true,
                StoryContextAnalysisResult.RelationType.EXPLICIT);
        var objective = new StoryContextAnalysisResult.ObjectiveUnderstanding(
                "The deployment declares the service dependency", List.of(), List.of(), List.of(), grounding);

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateObjectiveUnderstanding(
                objective, Set.of("other.yml")));
    }

    @Test
    void acceptsClaimSupportStatusRequirementsIncludingUnreferencedNotEstablished() {
        var supported = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED, List.of(EVIDENCE), null);
        var partial = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.PARTIALLY_SUPPORTED,
                List.of(EVIDENCE), "The second proposition is not established.");
        var notEstablished = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.NOT_ESTABLISHED,
                List.of(), "The authorized context does not establish this proposition.");
        var contradicted = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.CONTRADICTED,
                List.of(EVIDENCE), "The cited evidence conflicts with this proposition.");

        assertDoesNotThrow(() -> StoryContextResultValidator.validateClaimSupport(
                new StoryContextAnalysisResult.GroundingMetadata(
                        List.of(EVIDENCE), "FACTUAL_EXTRACTION", true, null,
                        List.of(supported, partial, notEstablished, contradicted)),
                Set.of("docker-compose.yml"),
                "objectiveUnderstanding"));
    }

    @Test
    void rejectsClaimSupportStatusReferenceAndQualificationViolations() {
        var noReferences = List.of(
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED, List.of(), null),
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.PARTIALLY_SUPPORTED, List.of(), "Partial"),
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.CONTRADICTED, List.of(), "Conflict"));
        for (var claim : noReferences) {
            assertThrows(IllegalStateException.class, () ->
                    StoryContextResultValidator.validateClaimSupport(
                            grounding(List.of(claim)), Set.of("docker-compose.yml"), "finding"));
        }

        var missingQualification = List.of(
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.PARTIALLY_SUPPORTED,
                        List.of(EVIDENCE), null),
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.NOT_ESTABLISHED, List.of(), "  "),
                claimSupport(StoryContextAnalysisResult.ClaimSupportStatus.CONTRADICTED,
                        List.of(EVIDENCE), null));
        for (var claim : missingQualification) {
            assertThrows(IllegalStateException.class, () ->
                    StoryContextResultValidator.validateClaimSupport(
                            grounding(List.of(claim)), Set.of("docker-compose.yml"), "finding"));
        }
    }

    @Test
    void rejectsClaimSupportReferencesOutsideCoreAllowList() {
        var claim = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED,
                List.of(new EvidenceRef("unauthorized.md", "unauthorized.md")),
                null);

        assertThrows(IllegalStateException.class, () ->
                StoryContextResultValidator.validateClaimSupport(
                        grounding(List.of(claim)), Set.of("docker-compose.yml"), "finding"));
    }

    @Test
    void claimSupportCannotReplaceHistoricalObjectiveSummaryGrounding() {
        var claim = claimSupport(
                StoryContextAnalysisResult.ClaimSupportStatus.SUPPORTED, List.of(EVIDENCE), null);
        var objective = new StoryContextAnalysisResult.ObjectiveUnderstanding(
                "The summary remains ungrounded at the existing finding level.",
                List.of(), List.of(), List.of(),
                new StoryContextAnalysisResult.GroundingMetadata(
                        List.of(), "FACTUAL_EXTRACTION", false, null, List.of(claim)));

        assertThrows(IllegalStateException.class, () ->
                StoryContextResultValidator.validateObjectiveUnderstanding(
                        objective, Set.of("docker-compose.yml")));
    }

    private static StoryContextAnalysisResult.GroundingMetadata grounding(
            List<StoryContextAnalysisResult.ClaimSupport> claims) {
        return new StoryContextAnalysisResult.GroundingMetadata(
                List.of(EVIDENCE), "FACTUAL_EXTRACTION", true, null, claims);
    }

    private static StoryContextAnalysisResult.ClaimSupport claimSupport(
            StoryContextAnalysisResult.ClaimSupportStatus status,
            List<EvidenceRef> references,
            String qualification) {
        return new StoryContextAnalysisResult.ClaimSupport(
                "The claim is bounded.", "FACTUAL_EXTRACTION", references, status, qualification);
    }

    @Test
    void rejectsUngroundedImplementationPreparation() {
        var preparation = new StoryContextAnalysisResult.ImplementationPreparation(
                List.of(new StoryContextAnalysisResult.ImplementationFile(
                        "docker-compose.yml", "Inferred without evidence", List.of())),
                List.of(), List.of());

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateImplementationPreparation(
                preparation, Set.of("docker-compose.yml")));
    }

    @Test
    void rejectsUnauthorizedImplementationPreparationEvidence() {
        var preparation = new StoryContextAnalysisResult.ImplementationPreparation(
                List.of(new StoryContextAnalysisResult.ImplementationFile(
                        "docker-compose.yml", "Uses an unauthorized reference", List.of(EVIDENCE))),
                List.of(), List.of());

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateImplementationPreparation(
                preparation, Set.of("other-file.yml")));
    }

    @Test
    void rejectsEvidenceThatOnlyContainsTheAffectedPathAsASubstring() {
        var preparation = new StoryContextAnalysisResult.ImplementationPreparation(
                List.of(new StoryContextAnalysisResult.ImplementationFile(
                        "docker-compose.yml", "Uses a similarly named resource",
                        List.of(new EvidenceRef("docker-compose.yml.bak", "devlog://files/docker-compose.yml.bak")))),
                List.of(), List.of());

        assertThrows(IllegalStateException.class, () -> StoryContextResultValidator.validateImplementationPreparation(
                preparation, Set.of("docker-compose.yml.bak")));
    }

    @Test
    void acceptsAffectedPathWhenTheAuthorizedContractCarriesTheResource() {
        var preparation = new StoryContextAnalysisResult.ImplementationPreparation(
                List.of(new StoryContextAnalysisResult.ImplementationFile(
                         "mcp-server/src/main/java/Tool.java", "Evidence-backed file",
                        List.of(new EvidenceRef("evidence-1", null)))),
                List.of(), List.of());

        assertDoesNotThrow(() -> StoryContextResultValidator.validateImplementationPreparation(
                preparation, Set.of("evidence-1"),
                Map.of("evidence-1", "mcp-server/src/main/java/Tool.java")));
    }
}
