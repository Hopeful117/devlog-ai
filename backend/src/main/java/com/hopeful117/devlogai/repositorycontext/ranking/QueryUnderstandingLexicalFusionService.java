package com.hopeful117.devlogai.repositorycontext.ranking;

import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceCriterion;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Fuses the original and Query Understanding lexical retrievals.
 *
 * <p>This is deliberately separate from the existing lexical/semantic RRF
 * implementation. The balanced interleave is used after the targeted
 * observation showed that candidate RRF could consume the current document
 * budget before an enriched-only candidate was admitted.</p>
 */
@Component
public class QueryUnderstandingLexicalFusionService {
    public static final int CANDIDATE_K = 60;
    public static final int ORIGINAL_WEIGHT = 2;
    public static final int ENRICHED_WEIGHT = 1;

    public List<RepositoryEvidence> fuse(
            List<RepositoryEvidence> originalRanked,
            List<RepositoryEvidence> enrichedRanked
    ) {
        Map<String, RankedEvidence> byIdentity = collect(originalRanked, enrichedRanked);
        List<String> order = balancedOrder(originalRanked, enrichedRanked);
        return java.util.stream.IntStream.range(0, order.size())
                .mapToObj(index -> scoreBalanced(byIdentity.get(order.get(index)), index))
                .toList();
    }

    /**
     * Candidate policy retained for targeted comparison and regression tests.
     * It is not the production policy selected by {@link #fuse(List, List)}.
     */
    public List<RepositoryEvidence> fuseCandidateRrf(
            List<RepositoryEvidence> originalRanked,
            List<RepositoryEvidence> enrichedRanked
    ) {
        Map<String, RankedEvidence> byIdentity = collect(originalRanked, enrichedRanked);
        return byIdentity.values().stream()
                .map(this::scoreCandidateRrf)
                .sorted(Comparator.comparingInt(RepositoryEvidence::relevanceScore).reversed()
                        .thenComparing(RepositoryEvidence::reference))
                .toList();
    }

    private Map<String, RankedEvidence> collect(
            List<RepositoryEvidence> originalRanked,
            List<RepositoryEvidence> enrichedRanked
    ) {
        Map<String, RankedEvidence> byIdentity = new LinkedHashMap<>();
        add(byIdentity, originalRanked, true);
        add(byIdentity, enrichedRanked, false);
        return byIdentity;
    }

    private List<String> balancedOrder(
            List<RepositoryEvidence> originalRanked,
            List<RepositoryEvidence> enrichedRanked
    ) {
        Set<String> identities = new LinkedHashSet<>();
        int limit = Math.max(originalRanked.size(), enrichedRanked.size());
        for (int index = 0; index < limit; index++) {
            if (index < originalRanked.size()) identities.add(originalRanked.get(index).reference());
            if (index < enrichedRanked.size()) identities.add(enrichedRanked.get(index).reference());
        }
        return List.copyOf(identities);
    }

    private void add(Map<String, RankedEvidence> target,
                     List<RepositoryEvidence> ranked,
                     boolean original) {
        for (int index = 0; index < ranked.size(); index++) {
            RepositoryEvidence evidence = ranked.get(index);
            RankedEvidence current = target.computeIfAbsent(
                    evidence.reference(), ignored -> new RankedEvidence());
            if (original) {
                current.originalRank = Math.min(current.originalRank, index + 1);
                current.original = evidence;
            } else {
                current.enrichedRank = Math.min(current.enrichedRank, index + 1);
                current.enriched = evidence;
            }
        }
    }

    private RepositoryEvidence scoreCandidateRrf(RankedEvidence ranked) {
        RepositoryEvidence base = ranked.original != null ? ranked.original : ranked.enriched;
        double raw = (ranked.originalRank == Integer.MAX_VALUE
                ? 0 : (double) ORIGINAL_WEIGHT / (CANDIDATE_K + ranked.originalRank))
                + (ranked.enrichedRank == Integer.MAX_VALUE
                ? 0 : (double) ENRICHED_WEIGHT / (CANDIDATE_K + ranked.enrichedRank));
        double maximum = (double) (ORIGINAL_WEIGHT + ENRICHED_WEIGHT) / (CANDIDATE_K + 1);
        int score = (int) Math.round(Math.min(100, raw / maximum * 100));

        Set<String> modes = new LinkedHashSet<>();
        if (ranked.original != null) modes.add("ORIGINAL");
        if (ranked.enriched != null) modes.add("ENRICHED");

        Map<String, String> metadata = new LinkedHashMap<>(base.extractionMetadata());
        metadata.put("queryUnderstanding.discoveryModes", String.join(",", modes));
        metadata.put("queryUnderstanding.originalRank",
                ranked.originalRank == Integer.MAX_VALUE ? "" : Integer.toString(ranked.originalRank));
        metadata.put("queryUnderstanding.enrichedRank",
                ranked.enrichedRank == Integer.MAX_VALUE ? "" : Integer.toString(ranked.enrichedRank));
        metadata.put("queryUnderstanding.fusionPolicy", "candidate-rrf/"
                + ORIGINAL_WEIGHT + ":" + ENRICHED_WEIGHT + "/k=" + CANDIDATE_K);

        List<String> reasons = new ArrayList<>(base.rankingReasons());
        reasons.add("QUERY_UNDERSTANDING_DISCOVERY:" + String.join(",", modes));
        reasons.add("QUERY_UNDERSTANDING_CANDIDATE_RRF:" + score);
        EvidenceScore fusedScore = new EvidenceScore(
                "query-understanding-candidate-rrf-v1",
                Map.of(EvidenceCriterion.SEMANTIC_RELEVANCE, score),
                Map.of(EvidenceCriterion.SEMANTIC_RELEVANCE, 100),
                score,
                reasons);
        return base.withRanking(fusedScore, reasons).withExtractionMetadata(metadata);
    }

    private RepositoryEvidence scoreBalanced(RankedEvidence ranked, int index) {
        RepositoryEvidence base = ranked.original != null ? ranked.original : ranked.enriched;
        Set<String> modes = modes(ranked);
        Map<String, String> metadata = metadata(ranked, modes, "balanced-interleave-v1");
        int score = Math.max(1, 100 - index);
        List<String> reasons = new ArrayList<>(base.rankingReasons());
        reasons.add("QUERY_UNDERSTANDING_DISCOVERY:" + String.join(",", modes));
        reasons.add("QUERY_UNDERSTANDING_BALANCED_INTERLEAVE:" + score);
        return base.withRanking(new EvidenceScore(
                        "query-understanding-balanced-interleave-v1",
                        Map.of(EvidenceCriterion.SEMANTIC_RELEVANCE, score),
                        Map.of(EvidenceCriterion.SEMANTIC_RELEVANCE, 100),
                        score,
                        reasons), reasons)
                .withExtractionMetadata(metadata);
    }

    private Set<String> modes(RankedEvidence ranked) {
        Set<String> modes = new LinkedHashSet<>();
        if (ranked.original != null) modes.add("ORIGINAL");
        if (ranked.enriched != null) modes.add("ENRICHED");
        return modes;
    }

    private Map<String, String> metadata(
            RankedEvidence ranked, Set<String> modes, String policy) {
        RepositoryEvidence base = ranked.original != null ? ranked.original : ranked.enriched;
        Map<String, String> metadata = new LinkedHashMap<>(base.extractionMetadata());
        metadata.put("queryUnderstanding.discoveryModes", String.join(",", modes));
        metadata.put("queryUnderstanding.originalRank",
                ranked.originalRank == Integer.MAX_VALUE ? "" : Integer.toString(ranked.originalRank));
        metadata.put("queryUnderstanding.enrichedRank",
                ranked.enrichedRank == Integer.MAX_VALUE ? "" : Integer.toString(ranked.enrichedRank));
        metadata.put("queryUnderstanding.fusionPolicy", policy);
        return metadata;
    }

    private static final class RankedEvidence {
        private RepositoryEvidence original;
        private RepositoryEvidence enriched;
        private int originalRank = Integer.MAX_VALUE;
        private int enrichedRank = Integer.MAX_VALUE;

        private RankedEvidence() { }
    }
}
