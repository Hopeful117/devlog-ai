package com.hopeful117.devlogai.validation.dto.request;

import com.hopeful117.devlogai.insight.entity.InsightSeverity;
import com.hopeful117.devlogai.validation.entity.ValidationDecision;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.UUID;

/**
 * One decision of a client-confirmed batch.
 *
 * @param comment short enough to be displayed in full before it is recorded
 * @param contentDigest digest returned by the preview; required on submission, ignored by the preview
 */
public record ClientDecisionRequest(
        @NotNull UUID proposalId,
        @NotNull ValidationDecision decision,
        @Size(max = 300) String comment,
        InsightSeverity insightSeverity,
        String contentDigest
) {
}
