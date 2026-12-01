package com.hopeful117.devlogai.retrieval.space;

import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.Optional;

/**
 * Single Core authority deriving the expected vector space from configuration
 * and verifying the technical facts reported by the AI Engine. The AI Engine's
 * own {@code vector_space_id} string is diagnostic only and never consulted.
 */
@Component
public class VectorSpaceIdentityResolver {

    private static final Logger log = LoggerFactory.getLogger(VectorSpaceIdentityResolver.class);

    private final Optional<VectorSpaceIdentity> expected;

    public VectorSpaceIdentityResolver(VectorSpaceProperties properties) {
        this.expected = derive(properties);
        if (expected.isEmpty()) {
            log.info("Embedding vector space is not configured; semantic retrieval paths stay empty");
        }
    }

    public static VectorSpaceIdentityResolver of(VectorSpaceProperties properties) {
        return new VectorSpaceIdentityResolver(properties);
    }

    public Optional<VectorSpaceIdentity> expected() {
        return expected;
    }

    public Optional<String> expectedKey() {
        return expected.map(VectorSpaceIdentity::canonicalKey);
    }

    public Optional<VectorSpaceIdentity> observed(EmbeddingResponse response) {
        if (response == null) return Optional.empty();
        try {
            return Optional.of(VectorSpaceIdentity.cosine(
                    response.configuredProvider(), response.resolvedModel(),
                    response.dimensions(), response.vectorSpaceProfile()));
        } catch (RuntimeException invalid) {
            return Optional.empty();
        }
    }

    /** True only when an expected space exists and the response belongs to it. */
    public boolean compatible(EmbeddingResponse response) {
        if (expected.isEmpty()) return false;
        var observedIdentity = observed(response);
        boolean match = observedIdentity.isPresent() && expected.get().equals(observedIdentity.get());
        if (!match) {
            log.warn("Embedding response vector space {} does not match expected {}",
                    observedIdentity.map(VectorSpaceIdentity::canonicalKey).orElse("<invalid>"),
                    expected.get().canonicalKey());
        }
        return match;
    }

    private static Optional<VectorSpaceIdentity> derive(VectorSpaceProperties properties) {
        if (properties == null || blank(properties.provider())
                || blank(properties.resolvedModel()) || blank(properties.profile())) {
            return Optional.empty();
        }
        return Optional.of(VectorSpaceIdentity.cosine(
                properties.provider(), properties.resolvedModel(),
                VectorSpaceIdentity.SUPPORTED_DIMENSIONS, properties.profile()));
    }

    private static boolean blank(String value) {
        return value == null || value.isBlank();
    }
}
