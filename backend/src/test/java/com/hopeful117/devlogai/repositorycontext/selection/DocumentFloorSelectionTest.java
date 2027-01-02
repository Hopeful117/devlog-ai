package com.hopeful117.devlogai.repositorycontext.selection;

import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Story 0330: repository documents keep a bounded place in a question-driven selection. */
class DocumentFloorSelectionTest {
    private static final String FLOOR = "SELECTED_BY_DOCUMENT_FLOOR";

    private final BudgetedDiverseEvidenceSelector selector =
            new BudgetedDiverseEvidenceSelector();

    private static final EvidencePrecisionPolicy POLICY =
            new EvidencePrecisionPolicy("test", "v1", 50, 35, 25, 20, 75);

    @Test
    void higherRankedEvidenceCannotStarveDocuments() {
        List<RepositoryEvidence> ranked = crowd();
        ranked.add(evidence("adr-1", "ADR_DOCUMENT", 64, 750));
        ranked.add(evidence("adr-2", "ADR_DOCUMENT", 63, 750));
        ranked.add(evidence("adr-3", "ADR_DOCUMENT", 58, 750));
        ranked.add(evidence("story-1", "STORY_DOCUMENT", 50, 1000));
        ranked.add(evidence("story-2", "STORY_DOCUMENT", 45, 1000));

        var result = selector.select(ranked, request("Which ADRs apply?", 60, 12000));

        assertEquals(List.of("adr-1", "story-1", "adr-2"), reservedByFloor(result));
        assertEquals(60, result.selected().size());
    }

    @Test
    void withoutAQuestionSelectionIsUnchanged() {
        List<RepositoryEvidence> ranked = crowd();
        ranked.add(evidence("adr-1", "ADR_DOCUMENT", 64, 750));

        var result = selector.select(ranked, request(null, 60, 12000));

        assertTrue(reservedByFloor(result).isEmpty());
        assertEquals("EVIDENCE_ITEM_BUDGET_EXCEEDED", reason(result, "adr-1"));
    }

    @Test
    void irrelevantDocumentsAreNotReserved() {
        List<RepositoryEvidence> ranked = crowd();
        ranked.add(evidence("adr-1", "ADR_DOCUMENT", 34, 750));

        var result = selector.select(ranked, request("Which ADRs apply?", 60, 12000));

        assertTrue(reservedByFloor(result).isEmpty());
        assertEquals("INSUFFICIENT_RELEVANCE", reason(result, "adr-1"));
    }

    @Test
    void documentsStayWithinAThirdOfTheTokenBudget() {
        List<RepositoryEvidence> ranked = new ArrayList<>();
        ranked.add(evidence("adr-large", "ADR_DOCUMENT", 70, 2100));
        ranked.add(evidence("adr-1", "ADR_DOCUMENT", 64, 1200));
        ranked.add(evidence("story-1", "STORY_DOCUMENT", 60, 900));
        ranked.add(evidence("adr-2", "ADR_DOCUMENT", 58, 700));

        var result = selector.select(ranked, request("Which ADRs apply?", 60, 6000));

        // adr-large exceeds the bound of 2000, story-1 no longer fits beside adr-1
        assertEquals(List.of("adr-1", "adr-2"), reservedByFloor(result));
    }

    private List<RepositoryEvidence> crowd() {
        List<RepositoryEvidence> ranked = new ArrayList<>();
        for (String kind : List.of("COMMIT", "CHANGED_FILE", "SOURCE_FILE", "TEST_FILE", "CONFIG_FILE"))
            for (int index = 0; index < 12; index++)
                ranked.add(evidence(kind + "-" + index, kind, 90, 10));
        return ranked;
    }

    private List<String> reservedByFloor(EvidenceSelector.SelectionResult result) {
        return result.selected().stream().map(RepositoryEvidence::reference)
                .filter(reference -> FLOOR.equals(reason(result, reference))).toList();
    }

    private String reason(EvidenceSelector.SelectionResult result, String reference) {
        return result.decisions().stream()
                .filter(value -> value.evidenceReference().equals(reference))
                .findFirst().orElseThrow().reason();
    }

    private ContextRequest request(String question, int maximumItems, int maximumTokens) {
        var profile = new ContextProfileDefinition("profile",
                ContextProfile.ENGINEERING_STORY, "v1", Map.of(),
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1, 100, POLICY);
        var plan = new ContextPlan("v2", List.of(profile), Map.of(),
                profile.preferredLayers(), 1, POLICY, List.of());
        return new ContextRequest(
                org.mockito.Mockito.mock(
                        com.hopeful117.devlogai.analysis.context.AnalysisContext.class),
                org.mockito.Mockito.mock(
                        com.hopeful117.devlogai.intent.model.IntentDefinition.class),
                null, List.of(), plan, new RepositoryContext.ContextBudget(
                maximumItems, 500, 20, maximumTokens), null, question);
    }

    private RepositoryEvidence evidence(String reference, String kind, int score, int tokens) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                kind, reference, reference, Instant.EPOCH,
                new EvidenceScore("test", Map.of(), Map.of(), score, List.of()),
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                "DETERMINISTIC_EXTRACTION", "repository", reference, reference),
                Map.of(), tokens, List.of());
    }
}
