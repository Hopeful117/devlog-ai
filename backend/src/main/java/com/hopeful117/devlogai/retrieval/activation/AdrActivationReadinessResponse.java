package com.hopeful117.devlogai.retrieval.activation;

import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanResponse;

import java.util.List;

/** Story 0270 D5: READY only when every blocking check passes. Details never carry secrets or content. */
public record AdrActivationReadinessResponse(
        Status status,
        List<Check> checks,
        AdrIndexingPlanResponse plan) {

    public enum Status { READY, BLOCKED }

    public record Check(String id, boolean passed, boolean blocking, String detail) {
    }
}
