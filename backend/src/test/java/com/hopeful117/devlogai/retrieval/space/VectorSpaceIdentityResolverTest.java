package com.hopeful117.devlogai.retrieval.space;

import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class VectorSpaceIdentityResolverTest {

    private static final VectorSpaceProperties GEMINI = new VectorSpaceProperties(
            "gemini", "models/gemini-embedding-2", "asymmetric-search-text-v1");

    private static EmbeddingResponse response(String provider, String resolvedModel, int dims, String profile) {
        return new EmbeddingResponse(List.of(new float[dims]), "gemini-embedding-2", dims, provider,
                "gemini-embedding-2", resolvedModel, null, "REQUEST_TARGET",
                "python-claim-is-ignored", profile);
    }

    @Test
    void expectedIdentityComesFromConfigurationWithFixedDimensionsAndMetric() {
        var resolver = new VectorSpaceIdentityResolver(GEMINI);

        assertThat(resolver.expectedKey()).contains(
                "vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1");
    }

    @Test
    void incompleteConfigurationMeansNoExpectedSpaceAndNothingIsCompatible() {
        for (var properties : List.of(
                new VectorSpaceProperties(null, "m", "p"),
                new VectorSpaceProperties("gemini", " ", "p"),
                new VectorSpaceProperties("gemini", "m", ""))) {
            var resolver = new VectorSpaceIdentityResolver(properties);
            assertThat(resolver.expected()).isEmpty();
            assertThat(resolver.compatible(response("gemini", "m", 1536, "p"))).isFalse();
        }
        assertThat(new VectorSpaceIdentityResolver(null).expected()).isEmpty();
    }

    @Test
    void documentAndQueryResponsesOfTheSameProfileShareTheIdentity() {
        var resolver = new VectorSpaceIdentityResolver(GEMINI);
        var document = response("gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1");
        var query = response("gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1");

        assertThat(resolver.observed(document)).isEqualTo(resolver.observed(query));
        assertThat(resolver.compatible(document)).isTrue();
        assertThat(resolver.compatible(query)).isTrue();
    }

    @Test
    void anyDifferingComponentIsIncompatible() {
        var resolver = new VectorSpaceIdentityResolver(GEMINI);

        assertThat(resolver.compatible(response("openai", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v1"))).isFalse();
        assertThat(resolver.compatible(response("gemini", "models/gemini-embedding-3", 1536, "asymmetric-search-text-v1"))).isFalse();
        assertThat(resolver.compatible(response("gemini", "models/gemini-embedding-2", 768, "asymmetric-search-text-v1"))).isFalse();
        assertThat(resolver.compatible(response("gemini", "models/gemini-embedding-2", 1536, "asymmetric-search-text-v2"))).isFalse();
    }

    @Test
    void malformedReportedIdentityIsIncompatibleNotAnError() {
        var resolver = new VectorSpaceIdentityResolver(GEMINI);

        assertThat(resolver.compatible(response("gemini", "models/gemini-embedding-2", 1536, null))).isFalse();
        assertThat(resolver.compatible(response("gem:ini", "models/gemini-embedding-2", 1536, "x"))).isFalse();
        assertThat(resolver.compatible(null)).isFalse();
    }

    @Test
    void aiEngineVectorSpaceIdClaimIsNeverAuthoritative() {
        var resolver = new VectorSpaceIdentityResolver(GEMINI);
        var forged = new EmbeddingResponse(List.of(new float[1536]), "gemini-embedding-2", 1536, "openai",
                "gemini-embedding-2", "text-embedding-3-small", null, "REQUEST_TARGET",
                "gemini:models/gemini-embedding-2:1536:asymmetric-search-text-v1", "default-v1");

        assertThat(resolver.compatible(forged)).isFalse();
    }
}
