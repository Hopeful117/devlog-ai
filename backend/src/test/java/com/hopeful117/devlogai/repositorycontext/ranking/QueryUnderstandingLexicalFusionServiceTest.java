package com.hopeful117.devlogai.repositorycontext.ranking;

import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class QueryUnderstandingLexicalFusionServiceTest {
    private final QueryUnderstandingLexicalFusionService fusion =
            new QueryUnderstandingLexicalFusionService();

    @Test
    void preservesBothChannelsAndDeduplicatesByCanonicalReference() {
        List<RepositoryEvidence> fused = fusion.fuse(
                List.of(evidence("shared"), evidence("original-only")),
                List.of(evidence("shared"), evidence("enriched-only")));

        assertThat(fused).extracting(RepositoryEvidence::reference)
                .containsExactly("shared", "original-only", "enriched-only");
        RepositoryEvidence shared = fused.getFirst();
        assertThat(shared.extractionMetadata())
                .containsEntry("queryUnderstanding.discoveryModes", "ORIGINAL,ENRICHED");
        assertThat(shared.relevanceScore()).isGreaterThan(fused.get(1).relevanceScore());
    }

    @Test
    void tieBreakIsStableByCanonicalReference() {
        List<RepositoryEvidence> original = List.of(evidence("b"), evidence("a"));
        List<RepositoryEvidence> fused = fusion.fuse(original, List.of());

        assertThat(fused).extracting(RepositoryEvidence::reference)
                .containsExactlyElementsOf(
                        fusion.fuse(original, List.of()).stream()
                                .map(RepositoryEvidence::reference).toList());
    }

    @Test
    void balancedPolicyAdmitsAnEnrichedCandidateAfterASharedHit() {
        List<RepositoryEvidence> fused = fusion.fuse(
                List.of(evidence("shared"), evidence("original-only")),
                List.of(evidence("shared"), evidence("enriched-only")));

        assertThat(fused).extracting(RepositoryEvidence::reference)
                .containsExactly("shared", "original-only", "enriched-only");
        assertThat(fused.get(2).extractionMetadata())
                .containsEntry("queryUnderstanding.discoveryModes", "ENRICHED");
        assertThat(fused.get(2).relevanceScore()).isGreaterThan(0);
    }

    @Test
    void candidateRrfRemainsAvailableForTheTargetedComparison() {
        List<RepositoryEvidence> fused = fusion.fuseCandidateRrf(
                List.of(evidence("shared"), evidence("original-only")),
                List.of(evidence("shared"), evidence("enriched-only")));

        assertThat(fused.getFirst().reference()).isEqualTo("shared");
        assertThat(fused.getFirst().extractionMetadata())
                .containsEntry("queryUnderstanding.fusionPolicy", "candidate-rrf/2:1/k=60");
    }

    private RepositoryEvidence evidence(String reference) {
        return new RepositoryEvidence(
                RepositoryContextLayer.RELATED_SOURCE_CODE, "SOURCE_FILE", reference,
                "summary", Instant.EPOCH, EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance(
                        "DETERMINISTIC_EXTRACTION", "repository", null, reference),
                Map.of(), 10, List.of());
    }
}
