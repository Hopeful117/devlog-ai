package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Story 0314: the production embedding client, with each question vector asked once and kept on disk
 * for every condition. Once frozen, a missing question vector is an error and never a new call.
 * It also spaces the calls out, before the quota admission, to stay under a tokens-per-minute limit.
 */
final class MeasuringEmbeddingClient implements EmbeddingClient {
    private static final JsonMapper JSON = JsonMapper.builder().build();

    private record Sent(long at, int tokens) {}

    private final EmbeddingClient production;
    private final Path file;
    private final int tokensPerMinute;
    private final long windowNanos;
    private final int haltAfterCalls;
    private final Map<String, EmbeddingResponse> questions = new ConcurrentHashMap<>();
    private final ThreadLocal<Integer> questionRequests = ThreadLocal.withInitial(() -> 0);
    private final Deque<Sent> window = new ArrayDeque<>();
    private int calls;
    private volatile boolean frozen;

    /**
     * @param tokensPerMinute 0 disables the pacing
     * @param haltAfterCalls  rehearsal only: kills the process after this many calls, 0 = never
     */
    MeasuringEmbeddingClient(EmbeddingClient production, Path file, int tokensPerMinute, int haltAfterCalls) {
        this(production, file, tokensPerMinute, haltAfterCalls, Duration.ofMinutes(1));
    }

    MeasuringEmbeddingClient(EmbeddingClient production, Path file, int tokensPerMinute, int haltAfterCalls,
                             Duration window) {
        this.windowNanos = window.toNanos();
        this.production = production;
        this.file = file;
        this.tokensPerMinute = tokensPerMinute;
        this.haltAfterCalls = haltAfterCalls;
        if (Files.exists(file)) {
            questions.putAll(JSON.readValue(file.toFile(),
                    JSON.getTypeFactory().constructMapType(Map.class, String.class, EmbeddingResponse.class)));
        }
    }

    @Override
    public Optional<EmbeddingResponse> embed(List<String> texts, String model, EmbeddingRole role) {
        if (role != EmbeddingRole.QUERY) return call(texts, model, role);
        questionRequests.set(questionRequests.get() + 1);
        EmbeddingResponse known = questions.get(texts.getFirst());
        if (known != null) return Optional.of(known);
        if (frozen) throw new IllegalStateException("A question vector is missing; the measurement never asks for it");
        Optional<EmbeddingResponse> answer = call(texts, model, role);
        answer.ifPresent(response -> {
            questions.put(texts.getFirst(), response);
            save();
        });
        return answer;
    }

    boolean knows(String question) {
        return questions.containsKey(question);
    }

    void freeze() {
        frozen = true;
    }

    /** Question vectors requested by this thread since the last call: what one real request would send. */
    int takeQuestionRequests() {
        int count = questionRequests.get();
        questionRequests.remove();
        return count;
    }

    private synchronized Optional<EmbeddingResponse> call(List<String> texts, String model, EmbeddingRole role) {
        if (frozen) throw new IllegalStateException("The measurement is frozen; no call is allowed");
        // Three characters per token: French and Markdown use more tokens than the usual four.
        pace(texts.stream().mapToInt(String::length).sum() / 3 + 10);
        Optional<EmbeddingResponse> answer = production.embed(texts, model, role);
        // The worst moment: the provider has answered and nothing is stored yet.
        if (haltAfterCalls > 0 && ++calls >= haltAfterCalls) Runtime.getRuntime().halt(137);
        return answer;
    }

    private void pace(int tokens) {
        if (tokensPerMinute <= 0) return;
        while (true) {
            long now = System.nanoTime();
            while (!window.isEmpty() && now - window.peek().at() >= windowNanos) window.poll();
            if (window.isEmpty() || window.stream().mapToInt(Sent::tokens).sum() + tokens <= tokensPerMinute) {
                window.add(new Sent(now, tokens));
                return;
            }
            pause((windowNanos - (now - window.peek().at())) / 1_000_000 + 1);
        }
    }

    static void pause(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(interrupted);
        }
    }

    private void save() {
        try {
            Path next = file.resolveSibling(file.getFileName() + ".tmp");
            JSON.writeValue(next.toFile(), questions);
            Files.move(next, file, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException failure) {
            throw new UncheckedIOException(failure);
        }
    }
}
