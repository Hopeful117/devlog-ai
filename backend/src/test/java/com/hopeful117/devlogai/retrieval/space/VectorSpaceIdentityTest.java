package com.hopeful117.devlogai.retrieval.space;

import org.junit.jupiter.api.Test;

import java.lang.reflect.RecordComponent;
import java.util.Arrays;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class VectorSpaceIdentityTest {

    @Test
    void canonicalKeyIsVersionedAndDeterministic() {
        var identity = VectorSpaceIdentity.cosine(
                "gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1");

        assertThat(identity.canonicalKey())
                .isEqualTo("vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1");
        assertThat(identity.canonicalKey()).isEqualTo(VectorSpaceIdentity.cosine(
                "gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1").canonicalKey());
    }

    @Test
    void normalizesProviderAndMetricCaseAndSurroundingWhitespace() {
        var identity = new VectorSpaceIdentity(" Gemini ", " models/gemini-embedding-2 ", 1536,
                "COSINE", " asymmetric-search-text-v1 ");

        assertThat(identity).isEqualTo(VectorSpaceIdentity.cosine(
                "gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1"));
    }

    @Test
    void sameDimensionsDifferentProviderModelOrProfileAreDistinctSpaces() {
        var base = VectorSpaceIdentity.cosine("openai", "text-embedding-3-small", 1536, "default-v1");

        assertThat(base).isNotEqualTo(VectorSpaceIdentity.cosine("gemini", "text-embedding-3-small", 1536, "default-v1"));
        assertThat(base).isNotEqualTo(VectorSpaceIdentity.cosine("openai", "text-embedding-3-large", 1536, "default-v1"));
        assertThat(base).isNotEqualTo(VectorSpaceIdentity.cosine("openai", "text-embedding-3-small", 1536, "default-v2"));
    }

    @Test
    void rejectsBlankSeparatorOrWhitespaceInComponents() {
        assertThatThrownBy(() -> VectorSpaceIdentity.cosine("", "m", 1536, "p"))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> VectorSpaceIdentity.cosine("a:b", "m", 1536, "p"))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> VectorSpaceIdentity.cosine("a", "m m", 1536, "p"))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> VectorSpaceIdentity.cosine("a", "m", 0, "p"))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> VectorSpaceIdentity.cosine("a", null, 1536, "p"))
                .isInstanceOf(NullPointerException.class);
    }

    /** D1: credentials, quota scope and project can never be part of the identity. */
    @Test
    void identityHasNoCredentialQuotaOrProjectComponent() {
        assertThat(Arrays.stream(VectorSpaceIdentity.class.getRecordComponents())
                .map(RecordComponent::getName))
                .containsExactly("provider", "resolvedModel", "dimensions", "distanceMetric", "profile");
        assertThat(Arrays.stream(VectorSpaceProperties.class.getRecordComponents())
                .map(RecordComponent::getName))
                .containsExactly("provider", "resolvedModel", "profile");
    }
}
