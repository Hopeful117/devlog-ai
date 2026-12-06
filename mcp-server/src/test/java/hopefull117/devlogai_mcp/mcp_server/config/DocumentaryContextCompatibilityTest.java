package hopefull117.devlogai_mcp.mcp_server.config;

import com.sun.net.httpserver.HttpServer;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.tool.EngineeringContextTool;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class DocumentaryContextCompatibilityTest {
    private static final String LEGACY = "/api/v1/projects/devlog-ai/engineering-context";
    private static final String STRICT = LEGACY + "/documentary-v1";

    @Test
    void oldRuntimeRedirectAndIncompleteAttestationsNeverCallTheLegacyEmbeddingRoute() throws Exception {
        var embeddingInvocations = new AtomicInteger();
        var strictRequests = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            try (exchange) {
                if (LEGACY.equals(exchange.getRequestURI().getPath())) {
                    embeddingInvocations.incrementAndGet();
                    exchange.sendResponseHeaders(500, -1);
                    return;
                }
                if (!STRICT.equals(exchange.getRequestURI().getPath())) {
                    exchange.sendResponseHeaders(404, -1);
                    return;
                }
                int call = strictRequests.incrementAndGet();
                if (call <= 2 || call == 5) {
                    if (call == 2) exchange.getResponseHeaders().add("Location", LEGACY);
                    exchange.sendResponseHeaders(call == 2 ? 302 : call == 5 ? 503 : 404, -1);
                    return;
                }
                String json = call == 3 ? "{}" : """
                        {"execution":{"appliedMode":"DOCUMENTARY_STRICT","embedding":true}}
                        """;
                byte[] body = json.getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            var principals = mock(McpAuthenticatedPrincipalProvider.class);
            when(principals.currentPrincipal(null)).thenReturn(Optional.of(
                    new McpAuthenticatedPrincipalProvider.McpPrincipal("human",
                            McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer test", null)));
            var legacy = mock(DevlogProjectContextClient.class);
            var mapper = new ObjectMapper();
            var client = new DevlogBackendClientConfiguration().devlogDocumentaryContextClient(
                    "http://127.0.0.1:" + server.getAddress().getPort(), principals);
            var tool = new EngineeringContextTool(legacy, mapper, principals, client);
            for (int i = 0; i < 5; i++) {
                String json = tool.getDocumentaryEngineeringContext("devlog-ai", "inspect", List.of(), null,
                        "Which ADR?", "a".repeat(40), "DOCUMENTARY_STRICT", null);
                assertThat(mapper.readTree(json).at("/error/code").asText()).isNotBlank();
            }
            assertThat(strictRequests.get()).isEqualTo(5);
            assertThat(embeddingInvocations.get()).isZero();
            verifyNoInteractions(legacy);
        } finally {
            server.stop(0);
        }
    }
}
