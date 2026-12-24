package com.hopeful117.devlogai.validation.dto.request;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * @param clientConfirmed the MCP server's statement that the user confirmed this exact batch in the
 *                        client. Core cannot observe the dialog (ADR-094, Trust limits).
 */
public record ClientDecisionBatchRequest(
        boolean clientConfirmed,
        @NotNull @Size(min = 1, max = MAX_DECISIONS) List<@NotNull @Valid ClientDecisionRequest> decisions
) {
    public static final int MAX_DECISIONS = 20;
}
