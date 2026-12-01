package com.hopeful117.devlogai.ai.engine.client;

import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import java.net.http.HttpClient;
import java.time.Duration;

/** Builds an operation-local client without changing shared AI Engine timeouts. */
public final class DeadlineBoundRestClient {
    private DeadlineBoundRestClient() {
    }

    public static RestClient withTimeout(RestClient base, Duration remaining) {
        if (remaining == null || remaining.isZero() || remaining.isNegative()) {
            throw new IllegalStateException("Query Understanding deadline expired");
        }
        HttpClient httpClient = HttpClient.newBuilder()
                .connectTimeout(remaining)
                .build();
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient);
        // Spring's JDK factory applies this as a request/response deadline,
        // including response-body reads (not merely socket inactivity).
        requestFactory.setReadTimeout(remaining);
        return base.mutate().requestFactory(requestFactory).build();
    }
}
