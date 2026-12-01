package com.hopeful117.devlogai.retrieval.activation;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Story 0270 D4: AI Engine embedding configuration, as reported without any provider call. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record EmbeddingConfigurationDescriptor(
        @JsonProperty("configured_provider") String configuredProvider,
        @JsonProperty("requested_model") String requestedModel,
        @JsonProperty("resolved_model") String resolvedModel,
        @JsonProperty("dimensions") Integer dimensions,
        @JsonProperty("vector_space_profile") String vectorSpaceProfile,
        @JsonProperty("credential_configured") boolean credentialConfigured) {
}
