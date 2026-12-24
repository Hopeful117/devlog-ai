package com.hopeful117.devlogai.validation.dto.request;

import com.hopeful117.devlogai.insight.entity.InsightSeverity;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.UUID;

/** Carries no reviewer: Core records the principal it authenticated. */
public record CreateValidationRequest(
        @NotNull
        UUID proposalId,

        @NotNull
        ValidationDecision decision,

        @Size(max = 2000)
        String comment,

        InsightSeverity insightSeverity
) {
    public CreateValidationRequest(UUID proposalId, ValidationDecision decision,
                                   String comment) {
        this(proposalId, decision, comment, null);
    }
}
