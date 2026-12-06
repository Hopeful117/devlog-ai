package com.hopeful117.devlogai.contracts.engineeringcontext;

/** Successful response of the strict-only Core endpoint. */
public record DocumentaryEngineeringContext(
        Execution execution,
        String requestedRevision,
        String resolvedRevision,
        String projectionStatus,
        EngineeringContext context
) {
    public static final String MODE = "DOCUMENTARY_STRICT";
    public static final String PROJECT_ROUTE = "/{projectSlug}/engineering-context/documentary-v1";

    public DocumentaryEngineeringContext(Execution execution, String requestedRevision, String resolvedRevision,
                                         EngineeringContext context) {
        this(execution, requestedRevision, resolvedRevision,
                context.evidence().isEmpty() ? "NO_PROOF_IN_CORE_PROJECTION" : "EVIDENCE_PROJECTED", context);
    }

    public record Execution(
            String appliedMode, Boolean generation, Boolean embedding, Boolean analysisSubmission,
            Boolean investigationAction, Boolean ingestion, Boolean indexing
    ) {
        public static final Execution STRICT = new Execution(MODE, false, false, false, false, false, false);
    }
}
