package com.hopeful117.devlogai.retrieval.client;

import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.sun.net.httpserver.HttpServer;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaAdmission;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaAdmissionKind;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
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
import java.util.UUID;
import static org.mockito.Mockito.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;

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
        EmbeddingQuotaScopeService quotaService = mock(EmbeddingQuotaScopeService.class);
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
            RestEmbeddingClient client = buildClient(
                    server.getAddress().getPort(), Duration.ofSeconds(5), quotaService);
            EmbeddingQuotaSuspendedException failure = assertThrows(
                    EmbeddingQuotaSuspendedException.class,
                    () -> client.embed(List.of("text"), "gemini-embedding-2",
                            com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.DOCUMENT));
            assertEquals("gemini", failure.provider());
            verify(quotaService).recordProviderFailure(any(UUID.class), argThat(providerFailure ->
                    "QUOTA_RATE_LIMIT".equals(providerFailure.category())
                            && "RESOURCE_EXHAUSTED".equals(providerFailure.providerCode())
                            && providerFailure.httpStatus() == 429
                            && providerFailure.retryAfterSeconds() == 12.0));
        } finally {
            server.stop(0);
        }
    }

    @Test
    void missingEmbeddingCapabilityReleasesAdmissionWithoutCountingProviderFailure() throws IOException {
        EmbeddingQuotaScopeService quotaService = mock(EmbeddingQuotaScopeService.class);
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            byte[] bytes = """
                    {"detail":{"category":"NOT_CONFIGURED","code":"EMBEDDING_PROVIDER_NOT_CONFIGURED"}}
                    """.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(503, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        try {
            RestEmbeddingClient client = buildClient(
                    server.getAddress().getPort(), Duration.ofSeconds(5), quotaService);
            assertThrows(EmbeddingCapabilityUnavailableException.class,
                    () -> client.embed(List.of("text"), "test-model",
                            com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.DOCUMENT));
            verify(quotaService).releaseUnattemptedAdmission(any(UUID.class));
            verify(quotaService, never()).recordProviderFailure(
                    any(UUID.class), any(EmbeddingProviderFailure.class));
        } finally {
            server.stop(0);
        }
    }

    private static String vector(String value) {
        return "[" + String.join(",", Collections.nCopies(1536, value)) + "]";
    }

    private static String response(List<String> vectors, String model, int dimensions) {
        return response(vectors, model, dimensions, "openai", "\"default-v1\"");
    }

    private static String response(List<String> vectors, String model, int dimensions,
            String provider, String profileJson) {
        return """
                {"embeddings":%s,"model":"%s","dimensions":%d,
                 "configured_provider":"%s","requested_model":"%s","resolved_model":"%s",
                 "provider_declared_model":"%s","identity_provenance":"PROVIDER_RESPONSE",
                 "vector_space_id":"%s:%s:%d:default-v1","vector_space_profile":%s}
                """.formatted(vectors, model, dimensions, provider, model, model, model,
                provider, model, dimensions, profileJson);
    }

    private static HttpServer serve(String json) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings", exchange -> {
            byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        return server;
    }

    // --- Story 0268 ---

    @Test
    void missingVectorSpaceProfileIsAnInvalidProviderResponse() throws IOException {
        EmbeddingQuotaScopeService quotaService = mock(EmbeddingQuotaScopeService.class);
        HttpServer server = serve(response(List.of(vector("0.1")), "text-embedding-3-small", 1536,
                "openai", "null"));
        try {
            Optional<EmbeddingResponse> result = buildClient(server.getAddress().getPort(),
                    Duration.ofSeconds(5), quotaService).embed(List.of("text"), "text-embedding-3-small",
                    com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY);
            assertTrue(result.isEmpty());
            org.mockito.Mockito.verify(quotaService).recordProviderFailure(
                    org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.eq("INVALID_PROVIDER_RESPONSE"),
                    org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.anyInt(),
                    org.mockito.ArgumentMatchers.any());
        } finally {
            server.stop(0);
        }
    }

    /** D6: the client never judges vector-space identity, so a mismatch is never a quota failure. */
    @Test
    void wellFormedResponseOfAnotherVectorSpaceIsAQuotaSuccess() throws IOException {
        EmbeddingQuotaScopeService quotaService = mock(EmbeddingQuotaScopeService.class);
        HttpServer server = serve(response(List.of(vector("0.1")), "text-embedding-3-small", 1536,
                "gemini", "\"asymmetric-search-text-v1\""));
        try {
            Optional<EmbeddingResponse> result = buildClient(server.getAddress().getPort(),
                    Duration.ofSeconds(5), quotaService).embed(List.of("text"), "text-embedding-3-small",
                    com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole.QUERY);
            assertTrue(result.isPresent());
            assertEquals("asymmetric-search-text-v1", result.get().vectorSpaceProfile());
            org.mockito.Mockito.verify(quotaService).recordSuccess(org.mockito.ArgumentMatchers.any());
            org.mockito.Mockito.verify(quotaService, org.mockito.Mockito.never()).recordProviderFailure(
                    org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.any(),
                    org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.anyInt(),
                    org.mockito.ArgumentMatchers.any());
        } finally {
            server.stop(0);
        }
    }

    private RestEmbeddingClient buildClient(int port, Duration readTimeout) {
        return buildClient(port, readTimeout, mock(EmbeddingQuotaScopeService.class));
    }

    private RestEmbeddingClient buildClient(
            int port, Duration readTimeout, EmbeddingQuotaScopeService quotaService) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setReadTimeout(readTimeout);
        RestClient restClient = RestClient.builder()
                .baseUrl("http://127.0.0.1:" + port)
                .requestFactory(factory)
                .build();
        when(quotaService.admit()).thenReturn(new EmbeddingQuotaAdmission(
                true, UUID.randomUUID(), EmbeddingQuotaAdmissionKind.NORMAL, "gemini", "default"));
        return new RestEmbeddingClient(restClient, quotaService);
    }
}
