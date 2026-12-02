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
 * @param lexicalEligible Story 0275 D3: lexical ADR paths kept as candidates (all of {@code lexical}
 *                        when the coverage cut-off did not apply)
 * @param lexicalCutoffApplied Story 0275 D2: the term-coverage cut-off was applied to lexical hits
 */
public record AdrDiscoveryTrace(
        List<String> lexical,
        List<SemanticHit> semantic,
        List<String> fused,
        List<String> admitted,
        java.util.Map<String, String> admissions,
        boolean semanticFloorApplied,
        List<String> lexicalEligible,
        boolean lexicalCutoffApplied
) {
    public AdrDiscoveryTrace {
        lexicalEligible = lexicalEligible == null ? List.copyOf(lexical) : List.copyOf(lexicalEligible);
        lexical = List.copyOf(lexical);
        semantic = List.copyOf(semantic);
        fused = List.copyOf(fused);
        admitted = List.copyOf(admitted);
        admissions = admissions == null ? java.util.Map.of()
                : java.util.Collections.unmodifiableMap(new java.util.LinkedHashMap<>(admissions));
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted) {
        this(lexical, semantic, fused, admitted, java.util.Map.of(), false, null, false);
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted, java.util.Map<String, String> admissions,
                             boolean semanticFloorApplied) {
        this(lexical, semantic, fused, admitted, admissions, semanticFloorApplied, null, false);
    }

    public record SemanticHit(String path, double distance) {}
}
