package com.hopeful117.devlogai.retrieval.space;

import java.util.Locale;
import java.util.Objects;

/**
 * Core-owned identity of an embedding vector space (Story 0268, ADR-080 D13).
 *
 * <p>Two vectors may be compared only when their identities are equal. The
 * identity deliberately has no credential, API key, quota scope or project
 * component: rotating a key or changing a quota scope never changes it.
 */
public record VectorSpaceIdentity(
        String provider,
        String resolvedModel,
        int dimensions,
        String distanceMetric,
        String profile) {

    public static final String KEY_VERSION = "vs1";
    public static final int SUPPORTED_DIMENSIONS = 1536;
    public static final String COSINE = "cosine";

    public VectorSpaceIdentity {
        provider = component("provider", provider).toLowerCase(Locale.ROOT);
        resolvedModel = component("resolvedModel", resolvedModel);
        distanceMetric = component("distanceMetric", distanceMetric).toLowerCase(Locale.ROOT);
        profile = component("profile", profile);
        if (dimensions <= 0) {
            throw new IllegalArgumentException("dimensions must be positive");
        }
    }

    public static VectorSpaceIdentity cosine(
            String provider, String resolvedModel, int dimensions, String profile) {
        return new VectorSpaceIdentity(provider, resolvedModel, dimensions, COSINE, profile);
    }

    /** Stable, human-readable, non-secret key persisted as {@code vector_space_id}. */
    public String canonicalKey() {
        return String.join(":", KEY_VERSION, provider, resolvedModel,
                Integer.toString(dimensions), distanceMetric, profile);
    }

    private static String component(String name, String value) {
        Objects.requireNonNull(value, name);
        String trimmed = value.trim();
        if (trimmed.isEmpty()) {
            throw new IllegalArgumentException(name + " must not be blank");
        }
        if (trimmed.indexOf(':') >= 0 || trimmed.chars().anyMatch(Character::isWhitespace)) {
            throw new IllegalArgumentException(name + " must not contain ':' or whitespace");
        }
        return trimmed;
    }
}
