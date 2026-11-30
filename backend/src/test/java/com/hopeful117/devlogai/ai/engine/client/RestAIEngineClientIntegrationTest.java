package com.hopeful117.devlogai.ai.engine.client;

import com.hopeful117.devlogai.ai.engine.dto.AiTaskSubmissionResponse;
import com.hopeful117.devlogai.ai.engine.dto.PromptRequest;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingRequest;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.InsightType;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.knowledge.selection.SelectedKnowledge;
import com.hopeful117.devlogai.knowledge.selection.SelectedKnowledgePromptProjectionService;
import com.hopeful117.devlogai.knowledge.selection.SemanticSectionComposer;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestReporter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class RestAIEngineClientIntegrationTest {
    private static final Logger log = LoggerFactory.getLogger(RestAIEngineClientIntegrationTest.class);

    @Test
    void queryUnderstandingReturnsNormallyWithinItsDeadline() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/query-understanding", exchange -> {
            exchange.getRequestBody().readAllBytes();
            byte[] body = """
                    {"reformulation":"authorization boundary","concepts":["credential binding"]}
                    """.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        try {
            Instant deadline = Instant.now().plusSeconds(2);
            RestAIEngineClient client = queryClient(server);
            var response = client.understandQuery(queryRequest(deadline), deadline);
            assertEquals("authorization boundary", response.reformulation());
            assertEquals(List.of("credential binding"), response.concepts());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void queryUnderstandingTransportUsesRemainingDeadlineOnlyForThatCall(TestReporter reporter)
            throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/query-understanding", exchange -> {
            exchange.getRequestBody().readAllBytes();
            try {
                Thread.sleep(600);
                byte[] body = """
                        {"reformulation":"late","concepts":["late"]}
                        """.getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            } catch (IOException ignored) {
                // The caller has timed out; the late response is discarded.
            } finally {
                exchange.close();
            }
        });
        server.start();
        try {
            Instant deadline = Instant.now().plusMillis(180);
            RestAIEngineClient client = queryClient(server);
            long started = System.nanoTime();
            assertThrows(com.hopeful117.devlogai.ai.engine.exception.AIEngineCommunicationException.class,
                    () -> client.understandQuery(queryRequest(deadline), deadline));
            long elapsedMillis = Duration.ofNanos(System.nanoTime() - started).toMillis();
            reporter.publishEntry("deadline-bounded-query-understanding-ms",
                    Long.toString(elapsedMillis));
            log.info("Deadline-bounded Query Understanding HTTP duration: {} ms", elapsedMillis);
            assertTrue(elapsedMillis >= 100 && elapsedMillis < 500,
                    "deadline-bounded HTTP call took " + elapsedMillis + "ms");

        } finally {
            server.stop(0);
        }
    }

    @Test
    void queryUnderstandingEnforcesTotalDeadlineWhileResponseBodyKeepsArriving(TestReporter reporter)
            throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v1/query-understanding", exchange -> {
            exchange.getRequestBody().readAllBytes();
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, 0);
            try {
                for (byte value : "{\"reformulation\":\"slow body response\"}".getBytes(StandardCharsets.UTF_8)) {
                    exchange.getResponseBody().write(value);
                    exchange.getResponseBody().flush();
                    Thread.sleep(80);
                }
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            } catch (IOException ignored) {
                // A bounded caller can abandon the response before this loop ends.
            } finally {
                exchange.close();
            }
        });
        server.start();
        try {
            Instant deadline = Instant.now().plusMillis(240);
            RestAIEngineClient client = queryClient(server);
            long started = System.nanoTime();
            assertThrows(com.hopeful117.devlogai.ai.engine.exception.AIEngineCommunicationException.class,
                    () -> client.understandQuery(queryRequest(deadline), deadline));
            long elapsedMillis = Duration.ofNanos(System.nanoTime() - started).toMillis();
            reporter.publishEntry("dripping-body-deadline-ms", Long.toString(elapsedMillis));
            log.info("Total-deadline Query Understanding HTTP duration: {} ms", elapsedMillis);
            assertTrue(elapsedMillis >= 150 && elapsedMillis < 550,
                    "total request deadline took " + elapsedMillis + "ms");
        } finally {
            server.stop(0);
        }
    }

    @Test
    void unavailableQueryUnderstandingTransportFailsPromptly() throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.start();
        int port = server.getAddress().getPort();
        server.stop(0);
        Instant deadline = Instant.now().plusSeconds(10);
        RestAIEngineClient client = new RestAIEngineClient(
                RestClient.builder().baseUrl("http://127.0.0.1:" + port).build());
        long started = System.nanoTime();
        assertThrows(com.hopeful117.devlogai.ai.engine.exception.AIEngineCommunicationException.class,
                () -> client.understandQuery(queryRequest(deadline), deadline));
        assertTrue(Duration.ofNanos(System.nanoTime() - started).toMillis() < 500);
    }

    @Test
    void shouldExchangeSubmissionContractOverHttp() throws IOException {
        UUID correlationId = UUID.randomUUID();
        UUID analysisId = UUID.randomUUID();
        UUID aiTaskId = UUID.randomUUID();
        UUID externalJobId = UUID.randomUUID();
        AtomicReference<String> receivedBody = new AtomicReference<>();
        HttpServer server = HttpServer.create(
                new InetSocketAddress("127.0.0.1", 0),
                0
        );
        server.createContext("/api/v1/ai/tasks", exchange -> respond(
                exchange,
                correlationId,
                externalJobId,
                receivedBody
        ));
        server.start();

        try {
            RestAIEngineClient client = new RestAIEngineClient(
                    RestClient.builder()
                            .baseUrl("http://127.0.0.1:" + server.getAddress().getPort())
                            .build()
            );

            IntentDefinition intent = new IntentDefinition(
                    "describe-project", "v1", "Describe",
                    List.of(InsightType.PROJECT_PRESENTATION),
                    List.of("traceable"),
                    Map.of("type", "object"),
                    "describe-project-prompt-v1"
            );
            UserGuidance guidance = UserGuidance.from(Map.of(
                    "focus", "architecture",
                    "priorities", List.of("Docker first")
            ));
            SelectedKnowledge knowledge = new SelectedKnowledge(
                    null, null, null, List.of(), List.of(),
                    new SelectedKnowledge.DiagnosticSnapshot(true, false, 0, 0),
                    List.of(), null, null, null);
            var projectedKnowledge =
                    new SelectedKnowledgePromptProjectionService(new ObjectMapper(), new SemanticSectionComposer()).toMap(knowledge);

            PromptRequest request = new PromptRequest(
                    UUID.randomUUID(),
                    correlationId,
                    analysisId,
                    aiTaskId,
                    AiTaskType.DECISION_PROPOSAL_GENERATION,
                    intent,
                    guidance,
                    projectedKnowledge,
                    Map.of("type", "object"),
                    Map.of(), // groundingContract
                    Map.of("source", "test")
            );

            AiTaskSubmissionResponse response = client.submit(request);

            assertEquals(correlationId, response.correlationId());
            assertTrue(response.accepted());
            assertEquals(externalJobId.toString(), response.externalJobId());
            assertNotNull(response.acceptedAt());
            assertNotNull(receivedBody.get());
            assertTrue(receivedBody.get().contains(
                    "\"correlationId\":\"" + correlationId + "\""
            ));
            assertTrue(receivedBody.get().contains(
                    "\"taskType\":\"DECISION_PROPOSAL_GENERATION\""
            ));
            assertTrue(receivedBody.get().contains(
                    "\"analysisId\":\"" + analysisId + "\""
            ));
        } finally {
            server.stop(0);
        }
    }

    private void respond(
            HttpExchange exchange,
            UUID correlationId,
            UUID externalJobId,
            AtomicReference<String> receivedBody
    ) throws IOException {
        assertEquals("POST", exchange.getRequestMethod());
        receivedBody.set(new String(
                exchange.getRequestBody().readAllBytes(),
                StandardCharsets.UTF_8
        ));
        byte[] response = """
                {
                  "correlationId": "%s",
                  "accepted": true,
                  "externalJobId": "%s",
                  "acceptedAt": "%s"
                }
                """.formatted(
                correlationId,
                externalJobId,
                Instant.parse("2026-07-21T20:00:00Z")
        ).getBytes(StandardCharsets.UTF_8);

        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(202, response.length);
        exchange.getResponseBody().write(response);
        exchange.close();
    }

    private RestAIEngineClient queryClient(HttpServer server) {
        return new RestAIEngineClient(RestClient.builder()
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort())
                .build());
    }

    private QueryUnderstandingRequest queryRequest(Instant deadline) {
        return new QueryUnderstandingRequest(
                UUID.randomUUID(), UUID.randomUUID(), "chatgpt", "test-model", Map.of(),
                "Where is authorization enforced?", "a".repeat(64),
                "query-understanding/v1", deadline);
    }
}
