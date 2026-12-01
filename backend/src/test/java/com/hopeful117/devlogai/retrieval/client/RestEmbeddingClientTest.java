package com.hopeful117.devlogai.retrieval.client;

import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class RestEmbeddingClientTest {

    @Test
    void shouldReturnEmbeddingsForValidRequest() throws IOException {
        AtomicReference<String> receivedBody = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            receivedBody.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            String vectorA = vector("0.1");
            String vectorB = vector("0.2");
            String responseJson = response(List.of(vectorA, vectorB), "text-embedding-3-small", 1536);
            byte[] bytes = responseJson.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        try {
            RestEmbeddingClient client = buildClient(server.getAddress().getPort(), Duration.ofSeconds(5));
            Optional<EmbeddingResponse> result = client.embed(List.of("text A", "text B"),
                    "text-embedding-3-small", com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY);
            assertTrue(result.isPresent());
            assertEquals(2, result.get().embeddings().size());
            assertEquals(1536, result.get().dimensions());
            assertEquals("text-embedding-3-small", result.get().model());
            assertNotNull(receivedBody.get());
            assertTrue(receivedBody.get().contains("\"texts\""));
            assertTrue(receivedBody.get().contains("text-embedding-3-small"));
            assertTrue(receivedBody.get().contains("\"role\":\"QUERY\""));
            assertEquals("openai", result.get().configuredProvider());
            assertEquals("text-embedding-3-small", result.get().requestedModel());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnEmptyOnTimeout() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            try { Thread.sleep(500); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
            exchange.close();
        });
        server.start();
        try {
            RestEmbeddingClient client = buildClient(server.getAddress().getPort(), Duration.ofMillis(100));
            Optional<EmbeddingResponse> result = client.embed(List.of("slow text"),
                    "text-embedding-3-small", com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY);
            assertTrue(result.isEmpty());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldReturnEmptyWhenResponseCountMismatch() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            String responseJson = response(List.of(vector("0.1")), "text-embedding-3-small", 1536);
            byte[] bytes = responseJson.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        try {
            RestEmbeddingClient client = buildClient(server.getAddress().getPort(), Duration.ofSeconds(5));
            // 2 texts but only 1 embedding returned
            Optional<EmbeddingResponse> result = client.embed(List.of("text A", "text B"),
                    "text-embedding-3-small", com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY);
            assertTrue(result.isEmpty());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void shouldPreserveNormalizedQuotaCategoryForCore() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            byte[] bytes = """
                    {"detail":{"category":"QUOTA_RATE_LIMIT","code":"RESOURCE_EXHAUSTED","retry_after_seconds":12}}
                    """.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(429, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        try {
            RestEmbeddingClient client = buildClient(server.getAddress().getPort(), Duration.ofSeconds(5));
            EmbeddingProviderFailure failure = assertThrows(
                    EmbeddingProviderFailure.class,
                    () -> client.embed(List.of("text"), "gemini-embedding-2",
                            com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.DOCUMENT));
            assertEquals("QUOTA_RATE_LIMIT", failure.category());
            assertEquals("RESOURCE_EXHAUSTED", failure.providerCode());
            assertEquals(429, failure.httpStatus());
            assertEquals(12.0, failure.retryAfterSeconds());
        } finally {
            server.stop(0);
        }
    }

    private static String vector(String value) {
        return "[" + String.join(",", Collections.nCopies(1536, value)) + "]";
    }

    private static String response(List<String> vectors, String model, int dimensions) {
        return """
                {"embeddings":%s,"model":"%s","dimensions":%d,
                 "configured_provider":"openai","requested_model":"%s","resolved_model":"%s",
                 "provider_declared_model":"%s","identity_provenance":"PROVIDER_RESPONSE",
                 "vector_space_id":"openai:%s:%d:default-v1"}
                """.formatted(vectors, model, dimensions, model, model, model, model, dimensions);
    }

    private RestEmbeddingClient buildClient(int port, Duration readTimeout) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setReadTimeout(readTimeout);
        RestClient restClient = RestClient.builder()
                .baseUrl("http://127.0.0.1:" + port)
                .requestFactory(factory)
                .build();
        return new RestEmbeddingClient(restClient);
    }
}
