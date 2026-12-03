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
 * @param shares Story 0276 D4: character limit (fair share) each admitted ADR was read with, so the
 *               prefix variant can be rebuilt from the same trace
 * @param excerpts Story 0276 D4: for each ADR admitted as an excerpt, the admitted character ranges
 *                 of the line-ending-normalized file (header first)
 */
public record AdrDiscoveryTrace(
        List<String> lexical,
        List<SemanticHit> semantic,
        List<String> fused,
        List<String> admitted,
        java.util.Map<String, String> admissions,
        boolean semanticFloorApplied,
        List<String> lexicalEligible,
        boolean lexicalCutoffApplied,
        java.util.Map<String, Integer> shares,
        java.util.Map<String, List<CharRange>> excerpts
) {
    public AdrDiscoveryTrace {
        lexicalEligible = lexicalEligible == null ? List.copyOf(lexical) : List.copyOf(lexicalEligible);
        lexical = List.copyOf(lexical);
        semantic = List.copyOf(semantic);
        fused = List.copyOf(fused);
        admitted = List.copyOf(admitted);
        admissions = admissions == null ? java.util.Map.of()
                : java.util.Collections.unmodifiableMap(new java.util.LinkedHashMap<>(admissions));
        shares = shares == null ? java.util.Map.of()
                : java.util.Collections.unmodifiableMap(new java.util.LinkedHashMap<>(shares));
        java.util.Map<String, List<CharRange>> copiedExcerpts = new java.util.LinkedHashMap<>();
        if (excerpts != null) excerpts.forEach((path, ranges) -> copiedExcerpts.put(path, List.copyOf(ranges)));
        excerpts = java.util.Collections.unmodifiableMap(copiedExcerpts);
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted, java.util.Map<String, String> admissions,
                             boolean semanticFloorApplied, List<String> lexicalEligible,
                             boolean lexicalCutoffApplied) {
        this(lexical, semantic, fused, admitted, admissions, semanticFloorApplied, lexicalEligible,
                lexicalCutoffApplied, null, null);
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted) {
        this(lexical, semantic, fused, admitted, java.util.Map.of(), false, null, false, null, null);
    }

    public AdrDiscoveryTrace(List<String> lexical, List<SemanticHit> semantic, List<String> fused,
                             List<String> admitted, java.util.Map<String, String> admissions,
                             boolean semanticFloorApplied) {
        this(lexical, semantic, fused, admitted, admissions, semanticFloorApplied, null, false, null, null);
    }

    /** Story 0276 D4: a semantic ADR hit with its best chunks (ordinal and distance only). */
    public record SemanticHit(String path, double distance, List<ChunkTrace> chunks) {
        public SemanticHit {
            chunks = chunks == null ? List.of() : List.copyOf(chunks);
        }

        public SemanticHit(String path, double distance) {
            this(path, distance, List.of());
        }
    }

    /**
     * Story 0276 D4: one matched chunk of a semantic hit; never its text. Story 0277 D3: the chunk's
     * character range in the line-ending-normalized file when it was hash-verified, else -1.
     */
    public record ChunkTrace(int ordinal, double distance, int start, int end) {
        /** Range unknown (chunk not verified against the admitted file): {@code -1, -1}. */
        public ChunkTrace(int ordinal, double distance) {
            this(ordinal, distance, -1, -1);
        }

        public ChunkTrace withRange(CharRange range) {
            return range == null ? this : new ChunkTrace(ordinal, distance, range.start(), range.end());
        }
    }

    /** Story 0276 D4: an admitted character range {@code [start, end)} of an ADR file. */
    public record CharRange(int start, int end) {}
}
