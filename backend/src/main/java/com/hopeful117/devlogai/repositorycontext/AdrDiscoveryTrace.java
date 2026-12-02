package com.hopeful117.devlogai.repositorycontext;

import java.util.List;

/**
 * Story 0272 D2: bounded, text-free trace of question-driven ADR discovery for one request.
 * Paths, ranks (list order) and semantic distances only; never question or document text.
 *
 * @param lexical  ADR paths in lexical discovery order
 * @param semantic ADR paths in semantic order, with cosine distance
 * @param fused    ADR paths in final candidate order (after RRF fusion and priority sort)
 * @param admitted ADR paths admitted as evidence (within the document admission cap and budget)
 * @param admissions Story 0273 D1: why each considered ADR was or was not admitted
 *                   ({@code ADMITTED}, {@code ADMITTED_TRUNCATED}, {@code BUDGET_EXHAUSTED},
 *                   {@code SKIPPED:<reason>}, {@code UNAVAILABLE})
 * @param semanticFloorApplied Story 0273 D3: the confident top semantic ADR replaced the lowest-ranked one
 */
public record AdrDiscoveryTrace(
        List<String> lexical,
        List<SemanticHit> semantic,
        List<String> fused,
        List<String> admitted,
        java.util.Map<String, String> admissions,
        boolean semanticFloorApplied
) {
    public AdrDiscoveryTrace {
        lexical = List.copyOf(lexical);
        semantic = List.copyOf(semantic);
        fused = List.copyOf(fused);
        admitted = List.copyOf(admitted);
        admissions = admissions == null ? java.util.Map.of()
                : java.util.Collections.unmodifiableMap(new java.util.LinkedHashMap<>(admissions));
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted) {
        this(lexical, semantic, fused, admitted, java.util.Map.of(), false);
    }

    public record SemanticHit(String path, double distance) {}
}
