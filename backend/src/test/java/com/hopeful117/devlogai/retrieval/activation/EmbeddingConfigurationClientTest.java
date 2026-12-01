package com.hopeful117.devlogai.retrieval.activation;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;

class EmbeddingConfigurationClientTest {

    private static HttpServer serve(int status, String json) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/embeddings/configuration", exchange -> {
            byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        return server;
    }

    private static EmbeddingConfigurationClient client(HttpServer server) {
        return new EmbeddingConfigurationClient(RestClient.builder()
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort()).build());
    }

    @Test
    void parsesTheDescriptor() throws IOException {
        HttpServer server = serve(200, """
                {"configured_provider":"gemini","requested_model":"gemini-embedding-2",
                 "resolved_model":"models/gemini-embedding-2","dimensions":1536,
                 "vector_space_profile":"asymmetric-search-text-v1","credential_configured":true}
                """);
        try {
            assertThat(client(server).describe()).contains(new EmbeddingConfigurationDescriptor(
                    "gemini", "gemini-embedding-2", "models/gemini-embedding-2", 1536,
                    "asymmetric-search-text-v1", true));
        } finally {
            server.stop(0);
        }
    }

    @Test
    void failureIsReportedAsUnavailable() throws IOException {
        HttpServer server = serve(500, "{}");
        try {
            assertThat(client(server).describe()).isEmpty();
        } finally {
            server.stop(0);
        }
    }
}
