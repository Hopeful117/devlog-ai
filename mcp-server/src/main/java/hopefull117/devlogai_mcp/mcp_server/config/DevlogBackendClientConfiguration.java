package hopefull117.devlogai_mcp.mcp_server.config;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogDocumentaryContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogResourceClient;
import hopefull117.devlogai_mcp.mcp_server.client.McpToolEventIngestClient;
import hopefull117.devlogai_mcp.mcp_server.companion.DevlogCompanionClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.ClientHttpRequestInterceptor;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.support.RestClientAdapter;
import org.springframework.web.service.invoker.HttpServiceProxyFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.net.http.HttpClient;

@Configuration
public class DevlogBackendClientConfiguration {
    private static final Logger log = LoggerFactory.getLogger(DevlogBackendClientConfiguration.class);

    @Bean
    DevlogProjectContextClient devLogProjectContextClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        return buildClient(baseUrl, DevlogProjectContextClient.class, principalProvider);
    }

    @Bean
    DevlogDocumentaryContextClient devlogDocumentaryContextClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        // A redirect to a legacy route must never be followed for a strict lookup.
        var factory = new JdkClientHttpRequestFactory(
                HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NEVER).build());
        var client = RestClient.builder().baseUrl(baseUrl).requestFactory(factory)
                .requestInterceptor(new BearerTokenAuthInterceptor(principalProvider))
                .requestInterceptor(loggingInterceptor()).build();
        return HttpServiceProxyFactory.builderFor(RestClientAdapter.create(client)).build()
                .createClient(DevlogDocumentaryContextClient.class);
    }

    @Bean
    DevlogResourceClient devlogResourceClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        return buildClient(baseUrl, DevlogResourceClient.class, principalProvider);
    }

    @Bean
    DevlogAdminClient devlogAdminClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        return buildClient(baseUrl, DevlogAdminClient.class, principalProvider);
    }

    @Bean
    DevlogCompanionClient devlogCompanionClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        return buildClient(baseUrl, DevlogCompanionClient.class, principalProvider);
    }

    @Bean
    McpToolEventIngestClient mcpToolEventIngestClient(
            @Value("${devlog.backend.base-url}") String baseUrl,
            McpAuthenticatedPrincipalProvider principalProvider
    ) {
        return buildClient(baseUrl, McpToolEventIngestClient.class, principalProvider);
    }

    private <T> T buildClient(String baseUrl, Class<T> clientType,
                               McpAuthenticatedPrincipalProvider principalProvider) {
        RestClient restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .requestInterceptor(new BearerTokenAuthInterceptor(principalProvider))
                .requestInterceptor(loggingInterceptor())
                .build();

        RestClientAdapter adapter = RestClientAdapter.create(restClient);

        HttpServiceProxyFactory factory =
                HttpServiceProxyFactory.builderFor(adapter).build();

        return factory.createClient(clientType);
    }

    private ClientHttpRequestInterceptor loggingInterceptor() {
        return (request, body, execution) -> {
            long startedAt = System.nanoTime();
            try {
                var response = execution.execute(request, body);
                String authDiagnostic = response.getHeaders().getFirst(DevlogAuthDiagnostic.HEADER_NAME);
                if (response.getStatusCode().value() == 401) {
                    log.warn("DevLog backend authentication failed method={} uri={} status={} authDiagnostic={} durationMs={}",
                            request.getMethod(), request.getURI(), response.getStatusCode().value(),
                            authDiagnostic, elapsedMillis(startedAt));
                } else {
                    log.info("DevLog backend request completed method={} uri={} status={} durationMs={}",
                        request.getMethod(), request.getURI(), response.getStatusCode().value(),
                        elapsedMillis(startedAt));
                }
                return response;
            } catch (Exception exception) {
                log.error("DevLog backend request failed method={} uri={} durationMs={} exceptionType={}",
                        request.getMethod(), request.getURI(), elapsedMillis(startedAt),
                        exception.getClass().getName());
                throw exception;
            }
        };
    }

    private long elapsedMillis(long startedAt) {
        return (System.nanoTime() - startedAt) / 1_000_000L;
    }
}
