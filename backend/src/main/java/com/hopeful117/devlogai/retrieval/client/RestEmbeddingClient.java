package com.hopeful117.devlogai.retrieval.client;

import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRequest;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaAdmission;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import java.util.List;
import java.util.Optional;
import java.util.Objects;

@Component
@Slf4j
public class RestEmbeddingClient implements EmbeddingClient {

    private static final ObjectMapper MAPPER = new ObjectMapper();
    private final RestClient restClient;
    private final EmbeddingQuotaScopeService quotaScopeService;

    public RestEmbeddingClient(
            @Qualifier("embeddingRestClient") RestClient restClient,
            EmbeddingQuotaScopeService quotaScopeService) {
        this.restClient = restClient;
        this.quotaScopeService = quotaScopeService;
    }

    @Override
    public Optional<EmbeddingResponse> embed(List<String> texts, String model, EmbeddingRole role) {
        EmbeddingQuotaAdmission admission = quotaScopeService.admit();
        if (!admission.admitted()) {
            throw new EmbeddingQuotaSuspendedException(admission.provider(), admission.scopeId());
        }
        long startedAt = System.nanoTime();
        try {
            EmbeddingResponse response = restClient.post()
                    .uri("/api/v1/embeddings")
                    .body(new EmbeddingRequest(texts, model, Objects.requireNonNull(role, "role")))
                    .retrieve()
                    .body(EmbeddingResponse.class);
            if (response == null || response.embeddings() == null || response.embeddings().size() != texts.size()
                    || response.configuredProvider() == null || response.requestedModel() == null
                    || response.resolvedModel() == null || response.identityProvenance() == null
                    || response.vectorSpaceId() == null || response.vectorSpaceProfile() == null
                    || response.dimensions() != 1536
                    || !model.equals(response.requestedModel())
                    || response.embeddings().stream().anyMatch(vector -> vector == null || vector.length != 1536
                    || java.util.Arrays.stream(toDoubleArray(vector)).anyMatch(value -> !Double.isFinite(value)))) {
                quotaScopeService.recordProviderFailure(
                        admission.leaseId(), "INVALID_PROVIDER_RESPONSE",
                        "EMBEDDING_RESPONSE_INVALID", 502, null);
                log.warn("Embedding response invalid: textCount={} responseSize={}",
                        texts.size(),
                        response == null ? "null" : (response.embeddings() == null ? "null-list" : response.embeddings().size()));
                return Optional.empty();
            }
            quotaScopeService.recordSuccess(admission.leaseId());
            log.debug("Embedding call succeeded textCount={} provider={} resolvedModel={} vectorSpace={} durationMs={}",
                    texts.size(), response.configuredProvider(), response.resolvedModel(),
                    response.vectorSpaceId(), elapsedMs(startedAt));
            return Optional.of(response);
        } catch (RestClientResponseException exception) {
            EmbeddingProviderFailure failure = parseProviderFailure(exception);
            if ("EMBEDDING_PROVIDER_NOT_CONFIGURED".equals(failure.providerCode())) {
                quotaScopeService.releaseUnattemptedAdmission(admission.leaseId());
                throw new EmbeddingCapabilityUnavailableException();
            }
            quotaScopeService.recordProviderFailure(admission.leaseId(), failure);
            if ("QUOTA_RATE_LIMIT".equalsIgnoreCase(failure.category())) {
                throw new EmbeddingQuotaSuspendedException(admission.provider(), admission.scopeId());
            }
            throw failure;
        } catch (ResourceAccessException exception) {
            quotaScopeService.recordProviderFailure(
                    admission.leaseId(), "TRANSIENT", "CORE_PROVIDER_NETWORK_ERROR", 503, null);
            log.warn("Embedding call timed out or connection refused textCount={} durationMs={}",
                    texts.size(), elapsedMs(startedAt));
            return Optional.empty();
        } catch (RestClientException exception) {
            quotaScopeService.recordProviderFailure(
                    admission.leaseId(), "TRANSIENT", "CORE_PROVIDER_CLIENT_ERROR", 503, null);
            log.warn("Embedding call failed textCount={} durationMs={} exceptionType={}",
                    texts.size(), elapsedMs(startedAt), exception.getClass().getSimpleName());
            return Optional.empty();
        }
    }

    private static double[] toDoubleArray(float[] values) {
        double[] converted = new double[values.length];
        for (int index = 0; index < values.length; index++) converted[index] = values[index];
        return converted;
    }

    private EmbeddingProviderFailure parseProviderFailure(RestClientResponseException exception) {
        String category = "TRANSIENT";
        String code = "HTTP_" + exception.getStatusCode().value();
        Double retryAfter = null;
        try {
            JsonNode detail = MAPPER.readTree(exception.getResponseBodyAsByteArray()).path("detail");
            if (detail.isObject()) {
                if (detail.path("category").isTextual()) category = detail.path("category").asText();
                if (detail.path("code").isTextual()) code = detail.path("code").asText();
                if (detail.path("retry_after_seconds").isNumber()) {
                    retryAfter = detail.path("retry_after_seconds").doubleValue();
                }
            }
        } catch (Exception ignored) {
            // Do not surface or log an untrusted provider response body.
        }
        log.warn("Embedding provider returned categorized failure category={} code={} status={}",
                category, code, exception.getStatusCode().value());
        return new EmbeddingProviderFailure(category, code, exception.getStatusCode().value(), retryAfter);
    }

    private long elapsedMs(long startedAt) {
        return (System.nanoTime() - startedAt) / 1_000_000;
    }
}
