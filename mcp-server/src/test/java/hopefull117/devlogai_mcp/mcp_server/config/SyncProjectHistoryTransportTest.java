package hopefull117.devlogai_mcp.mcp_server.config;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import hopefull117.devlogai_mcp.mcp_server.tool.SyncProjectHistoryTool;
import hopefull117.devlogai_mcp.mcp_server.tool.SyncProjectStoriesTool;
import io.modelcontextprotocol.spec.McpError;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.support.RestClientAdapter;
import org.springframework.web.service.invoker.HttpServiceProxyFactory;
import tools.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.catchThrowableOfType;

/** Runs the tool against a real HTTP server, through the production client configuration. */
class SyncProjectHistoryTransportTest {
    private static final UUID PROJECT = UUID.fromString("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee");
    private static final UUID SOURCE = UUID.fromString("11111111-2222-3333-4444-555555555555");
    private static final String SUCCESS = "{\"repositoryId\":\"" + SOURCE + "\",\"resolvedRevision\":\"abc\","
            + "\"discoveredCommits\":3,\"importedCommits\":2,\"existingCommits\":1}";
    private static final String SECRET = "jdbc:postgresql://internal-host";

    private final McpAuthenticatedPrincipalProvider principals = () -> Optional.of(
            new McpAuthenticatedPrincipalProvider.McpPrincipal("test",
                    McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer test-token", ""));
    private final AtomicInteger imports = new AtomicInteger();
    private final CountDownLatch release = new CountDownLatch(1);
    private final CountDownLatch finished = new CountDownLatch(1);
    private HttpServer core;
    private Handler onImport = exchange -> respond(exchange, 200, SUCCESS);

    @BeforeEach
    void startCore() throws IOException {
        core = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        core.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        core.createContext("/", exchange -> {
            String path = exchange.getRequestURI().getPath();
            if (path.endsWith("/imports") || path.endsWith("/stories/synchronize")) {
                imports.incrementAndGet();
                onImport.handle(exchange);
            } else if (path.contains("/sources/project/")) {
                respond(exchange, 200, "[{\"id\":\"" + SOURCE + "\",\"active\":true}]");
            } else {
                respond(exchange, 200, "{\"id\":\"" + PROJECT + "\",\"slug\":\"demo\",\"notes\":[]}");
            }
        });
        core.start();
    }

    @AfterEach
    void stopCore() {
        release.countDown();
        core.stop(0);
    }

    @Test
    void returnsTheResultCoreConfirmed() {
        assertThat(tool(null).syncProjectHistory("demo", null, null)).isEqualTo(SUCCESS);
        assertThat(imports).hasValue(1);
    }

    @ParameterizedTest
    @ValueSource(ints = {502, 503, 504})
    void proxyAnswerDoesNotDecideTheOutcome(int status) {
        // The installed route goes through nginx, which answers 504 after 60 s while Core keeps importing.
        onImport = exchange -> respond(exchange, status, "<html><h1>Gateway " + SECRET + "</h1></html>");
        assertUnknown(failure(null));
    }

    @Test
    void readTimeoutLeavesTheOutcomeUnknownWhileCoreFinishes() throws Exception {
        onImport = exchange -> {
            await(release);
            finished.countDown();
            respond(exchange, 200, SUCCESS);
        };
        assertUnknown(failure(Duration.ofMillis(300)));
        assertThat(finished.getCount()).as("Core was still importing when the tool answered").isEqualTo(1);
        release.countDown();
        assertThat(finished.await(5, TimeUnit.SECONDS)).isTrue();
        assertThat(imports).hasValue(1);
    }

    @Test
    void connectionClosedAfterSubmissionLeavesTheOutcomeUnknown() {
        onImport = HttpExchange::close;
        assertUnknown(failure(null));
    }

    @Test
    void truncatedSuccessBodyIsNotReportedAsSuccess() {
        onImport = exchange -> {
            exchange.getRequestBody().readAllBytes();
            exchange.sendResponseHeaders(200, 500);
            exchange.getResponseBody().write("{\"importedCommits\"".getBytes(StandardCharsets.UTF_8));
            exchange.getResponseBody().flush();
            exchange.close();
        };
        assertUnknown(failure(null));
    }

    @Test
    void emptySuccessBodyIsNotReportedAsSuccess() {
        onImport = exchange -> {
            exchange.sendResponseHeaders(200, -1);
            exchange.close();
        };
        assertUnknown(failure(null));
    }

    @Test
    void refusedConnectionIsAnUnavailableBackend() throws Exception {
        int closedPort;
        try (var socket = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
            closedPort = socket.getLocalPort();
        }
        McpError error = catchThrowableOfType(McpError.class, () -> new SyncProjectHistoryTool(
                new DevlogBackendClientConfiguration().devlogAdminClient(
                        "http://127.0.0.1:" + closedPort, principals), support(), principals)
                .syncProjectHistory("demo", null, null));
        assertThat(data(error)).containsEntry("code", "TRANSIENT_INFRASTRUCTURE");
        assertThat(error.getJsonRpcError().message()).isEqualTo("DevLog backend is unavailable");
        assertThat(imports).hasValue(0);
    }

    @ParameterizedTest
    @CsvSource({"500,INTERNAL_ERROR", "503,SOURCE_REVISION_UNAVAILABLE"})
    void failureReportedByCoreIsAConfirmedFailure(int status, String code) {
        onImport = exchange -> respond(exchange, status, "{\"status\":" + status + ",\"code\":\"" + code
                + "\",\"message\":\"" + SECRET + "\"}");
        McpError error = failure(null);
        assertThat(data(error)).containsEntry("code", "CORE_INTERNAL_ERROR").containsEntry("retryable", false);
        assertThat(error.getJsonRpcError().message())
                .isEqualTo("DevLog Core reported a failure during the project history import")
                .doesNotContain(SECRET);
        assertThat(imports).hasValue(1);
    }

    @ParameterizedTest
    @CsvSource({"400,FUNCTIONAL_ERROR", "401,CORE_AUTHENTICATION_FAILED", "403,CORE_AUTHORIZATION_FAILED",
            "404,CORE_RESOURCE_NOT_FOUND", "409,CORE_CONFLICT", "429,RATE_LIMITED"})
    void explicitClientErrorsKeepTheirClassification(int status, String code) {
        onImport = exchange -> respond(exchange, status, "{}");
        assertThat(data(failure(null))).containsEntry("code", code).containsEntry("retryable", false);
        assertThat(imports).hasValue(1);
    }

    @Test
    void anotherToolKeepsItsExistingClassification() {
        onImport = exchange -> respond(exchange, 504, "");
        var stories = new SyncProjectStoriesTool(admin(null), support(), principals);
        McpError error = catchThrowableOfType(McpError.class, () -> stories.syncProjectStories("demo", null, null));
        assertThat(data(error)).containsEntry("code", "TRANSIENT_INFRASTRUCTURE");
    }

    private void assertUnknown(McpError error) {
        assertThat(data(error)).isEqualTo(Map.of("source", "CORE", "category", "UNKNOWN",
                "code", "OPERATION_OUTCOME_UNKNOWN", "layer", "CORE", "retryable", false,
                "action", "RECONCILE_OPERATION_STATUS"));
        assertThat(error.getJsonRpcError().message())
                .contains("outcome of the project history import is unknown", "Do not repeat it automatically")
                .doesNotContain("unavailable", SECRET, "127.0.0.1", "test-token");
        assertThat(imports).as("the import must be submitted exactly once").hasValue(1);
    }

    private McpError failure(Duration readTimeout) {
        return catchThrowableOfType(McpError.class,
                () -> tool(readTimeout).syncProjectHistory("demo", null, null));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> data(McpError error) {
        return (Map<String, Object>) error.getJsonRpcError().data();
    }

    private SyncProjectHistoryTool tool(Duration readTimeout) {
        return new SyncProjectHistoryTool(admin(readTimeout), support(), principals);
    }

    private DevlogAdminClient admin(Duration readTimeout) {
        if (readTimeout == null) return new DevlogBackendClientConfiguration().devlogAdminClient(url(), principals);
        // Production sets no read timeout; this is the same client type with one, to exercise that failure.
        var factory = new JdkClientHttpRequestFactory();
        factory.setReadTimeout(readTimeout);
        return HttpServiceProxyFactory.builderFor(RestClientAdapter.create(
                RestClient.builder().baseUrl(url()).requestFactory(factory).build())).build()
                .createClient(DevlogAdminClient.class);
    }

    private ResourceSupport support() {
        var configuration = new DevlogBackendClientConfiguration();
        return new ResourceSupport(configuration.devLogProjectContextClient(url(), principals),
                configuration.devlogResourceClient(url(), principals), new ObjectMapper(), principals);
    }

    private String url() {
        return "http://127.0.0.1:" + core.getAddress().getPort();
    }

    private static void await(CountDownLatch latch) {
        try {
            latch.await(10, TimeUnit.SECONDS);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        }
    }

    private static void respond(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getRequestBody().readAllBytes();
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, bytes.length == 0 ? -1 : bytes.length);
        exchange.getResponseBody().write(bytes);
        exchange.close();
    }

    private interface Handler {
        void handle(HttpExchange exchange) throws IOException;
    }
}
