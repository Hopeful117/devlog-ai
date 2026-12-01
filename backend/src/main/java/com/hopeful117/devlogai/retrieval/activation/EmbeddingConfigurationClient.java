package com.hopeful117.devlogai.retrieval.activation;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.Optional;

/**
 * Reads the AI Engine embedding configuration descriptor (Story 0270 D4).
 * Deliberately bypasses the quota gate and the embedding client: it is not an
 * embedding call and never reaches the provider.
 */
@Component
public class EmbeddingConfigurationClient {

    private static final Logger log = LoggerFactory.getLogger(EmbeddingConfigurationClient.class);

    private final RestClient restClient;

    public EmbeddingConfigurationClient(@Qualifier("embeddingRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    public Optional<EmbeddingConfigurationDescriptor> describe() {
        try {
            return Optional.ofNullable(restClient.get()
                    .uri("/api/v1/embeddings/configuration")
                    .retrieve()
                    .body(EmbeddingConfigurationDescriptor.class));
        } catch (RuntimeException failure) {
            log.warn("AI Engine embedding configuration descriptor unavailable: {}",
                    failure.getClass().getSimpleName());
            return Optional.empty();
        }
    }
}
