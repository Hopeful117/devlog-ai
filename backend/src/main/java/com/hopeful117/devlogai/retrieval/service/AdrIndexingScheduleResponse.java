package com.hopeful117.devlogai.retrieval.service;

import java.util.UUID;

public record AdrIndexingScheduleResponse(
        UUID generationId,
        UUID sourceRepositoryId,
        String targetRevision,
        String status
) {
}
