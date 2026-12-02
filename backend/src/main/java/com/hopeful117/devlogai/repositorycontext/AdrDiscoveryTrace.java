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
 */
public record AdrDiscoveryTrace(
        List<String> lexical,
        List<SemanticHit> semantic,
        List<String> fused,
        List<String> admitted
) {
    public AdrDiscoveryTrace {
        lexical = List.copyOf(lexical);
        semantic = List.copyOf(semantic);
        fused = List.copyOf(fused);
        admitted = List.copyOf(admitted);
    }

    public record SemanticHit(String path, double distance) {}
}
