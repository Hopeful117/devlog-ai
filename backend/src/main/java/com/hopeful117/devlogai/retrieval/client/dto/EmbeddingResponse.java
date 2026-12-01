package com.hopeful117.devlogai.retrieval.client.dto;

import java.util.List;
import com.fasterxml.jackson.annotation.JsonProperty;

public record EmbeddingResponse(
        List<float[]> embeddings,
        String model,
        int dimensions,
        @JsonProperty("configured_provider") String configuredProvider,
        @JsonProperty("requested_model") String requestedModel,
        @JsonProperty("resolved_model") String resolvedModel,
        @JsonProperty("provider_declared_model") String providerDeclaredModel,
        @JsonProperty("identity_provenance") String identityProvenance,
        @JsonProperty("vector_space_id") String vectorSpaceId,
        @JsonProperty("vector_space_profile") String vectorSpaceProfile) {

    /**
     * Source-compatible constructor for existing tests and non-HTTP callers.
     * New wire responses must carry the complete identity metadata.
     */
    public EmbeddingResponse(List<float[]> embeddings, String model, int dimensions) {
        this(embeddings, model, dimensions, "legacy", model, model, null,
                "REQUEST_TARGET", "legacy:" + model + ":" + dimensions + ":default-v1", "default-v1");
    }
}
