package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

import static com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.DOCUMENT;
import static com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/** Story 0314: what protects the provider quota during the measurement. */
class MeasuringEmbeddingClientTest {
    @TempDir
    private Path directory;
    private final List<String> sent = new ArrayList<>();
    private final EmbeddingClient production = (List<String> texts, String model, EmbeddingRole role) -> {
        sent.add(texts.getFirst());
        return Optional.of(new EmbeddingResponse(List.of(new float[]{0.25f, 0.5f}), model, 2));
    };

    @Test
    void aQuestionIsAskedOnceEvenAfterARestartAndNeverOnceFrozen() {
        client(0).embed(List.of("one?"), "model", QUERY);
        MeasuringEmbeddingClient restarted = client(0);
        assertThat(restarted.embed(List.of("one?"), "model", QUERY).orElseThrow().embeddings().getFirst())
                .containsExactly(0.25f, 0.5f);
        assertThat(restarted.takeQuestionRequests()).isEqualTo(1);
        assertThat(restarted.takeQuestionRequests()).isZero();
        assertThat(sent).containsExactly("one?");

        restarted.freeze();
        assertThat(restarted.embed(List.of("one?"), "model", QUERY)).isPresent();
        assertThatThrownBy(() -> restarted.embed(List.of("two?"), "model", QUERY)).isInstanceOf(IllegalStateException.class);
        assertThatThrownBy(() -> restarted.embed(List.of("text"), "model", DOCUMENT)).isInstanceOf(IllegalStateException.class);
        assertThat(sent).containsExactly("one?");
    }

    @Test
    void callsAreSpacedOutToStayUnderTheTokenLimit() {
        MeasuringEmbeddingClient client = client(200);  // each text counts for 90 tokens: two per window
        long start = System.nanoTime();
        for (int call = 0; call < 5; call++) client.embed(List.of("x".repeat(240)), "model", DOCUMENT);
        assertThat(Duration.ofNanos(System.nanoTime() - start)).isBetween(Duration.ofMillis(600), Duration.ofSeconds(5));

        client.embed(List.of("x".repeat(3_000)), "model", DOCUMENT);  // larger than the limit: sent alone, never stuck
        assertThat(sent).hasSize(6);
    }

    private MeasuringEmbeddingClient client(int tokens) {
        return new MeasuringEmbeddingClient(production, directory.resolve("vectors.json"), tokens, 0, Duration.ofMillis(300));
    }
}
