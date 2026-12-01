package com.hopeful117.devlogai.ai.engine.dto;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

public record QueryUnderstandingRequest(
        UUID executionId,
        UUID credentialBindingId,
        String provider,
        String modelIdentifier,
        Map<String, Object> allowedParameters,
        String question,
        String questionDigest,
        String contractVersion,
        Instant deadlineAt
) {
}
