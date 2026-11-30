package com.hopeful117.devlogai.aicredentialbinding.service;

import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.ObjectMapper;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;

/** Registers only opaque binding metadata with the AI Engine over signed HTTP. */
@Component
public class AiEngineBindingClient {
    private static final String REGISTER_PATH = "/api/v1/ai/bindings/register";

    private final RestClient restClient;
    private final ObjectMapper objectMapper;
    private final Clock clock;
    @Value("${devlog.service-auth.secret:}")
    private String serviceSecret;

    public AiEngineBindingClient(
            @Qualifier("aiEngineRestClient") RestClient restClient,
            ObjectMapper objectMapper,
            Clock clock
    ) {
        this.restClient = restClient;
        this.objectMapper = objectMapper;
        this.clock = clock;
    }

    public void register(AiCredentialBinding binding) {
        register(binding, null);
    }

    public void register(AiCredentialBinding binding, Instant deadlineAt) {
        if (serviceSecret == null || serviceSecret.isBlank()) {
            throw new IllegalStateException("AI Engine service authentication is not configured");
        }
        Map<String, Object> payload = Map.of(
                "bindingId", binding.getId(),
                "taskId", binding.getAiTask() != null
                        ? binding.getAiTask().getId()
                        : binding.getQueryUnderstandingExecution().getId(),
                "provider", binding.getProvider(),
                "credentialHandle", binding.getCredentialHandle(),
                "expiresAt", binding.getExpiresAt().toString());
        byte[] body = body(payload);
        long timestamp = clock.instant().getEpochSecond();
        String nonce = UUID.randomUUID().toString();
        String requestId = UUID.randomUUID().toString();
        Map<String, String> headers = new AiEngineBindingRequestSigner(serviceSecret)
                .sign("POST", REGISTER_PATH, body, timestamp, nonce, requestId);

        RestClient requestClient = deadlineAt == null
                ? restClient
                : com.hopeful117.devlogai.ai.engine.client.DeadlineBoundRestClient.withTimeout(
                        restClient, Duration.between(clock.instant(), deadlineAt));
        requestClient.post()
                .uri(REGISTER_PATH)
                .contentType(MediaType.APPLICATION_JSON)
                .headers(httpHeaders -> headers.forEach(httpHeaders::set))
                .body(body)
                .retrieve()
                .toBodilessEntity();
    }

    private byte[] body(Map<String, Object> payload) {
        try {
            return objectMapper.writeValueAsBytes(payload);
        } catch (RuntimeException exception) {
            throw new IllegalStateException("unable to serialize AI binding registration", exception);
        }
    }
}
