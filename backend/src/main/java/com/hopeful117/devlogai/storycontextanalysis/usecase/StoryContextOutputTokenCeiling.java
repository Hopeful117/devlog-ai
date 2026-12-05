package com.hopeful117.devlogai.storycontextanalysis.usecase;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Operational per-generation ceiling shared with the AI Engine through
 * {@code LLM_MAX_OUTPUT_TOKENS}. Core reads it before authorizing a request.
 */
@Component
public final class StoryContextOutputTokenCeiling {
    private final String configuredValue;

    public StoryContextOutputTokenCeiling(
            @Value("${story-context.output-token-ceiling:}") String configuredValue) {
        this.configuredValue = configuredValue;
    }

    public Resolution resolve() {
        if (configuredValue == null || configuredValue.isBlank()) {
            return Resolution.invalid("BUDGET_OPERATIONAL_OUTPUT_LIMIT_MISSING",
                    "Operational Story Context output ceiling is not configured");
        }
        try {
            int value = Integer.parseInt(configuredValue.trim());
            if (value < 256 || value > 32_768) {
                return Resolution.invalid("BUDGET_OPERATIONAL_OUTPUT_LIMIT_INVALID",
                        "Operational Story Context output ceiling is outside the supported range");
            }
            return new Resolution(true, value, null, null);
        } catch (NumberFormatException exception) {
            return Resolution.invalid("BUDGET_OPERATIONAL_OUTPUT_LIMIT_INVALID",
                    "Operational Story Context output ceiling must be an integer");
        }
    }

    public record Resolution(boolean valid, int value, String code, String message) {
        private static Resolution invalid(String code, String message) {
            return new Resolution(false, -1, code, message);
        }
    }
}
