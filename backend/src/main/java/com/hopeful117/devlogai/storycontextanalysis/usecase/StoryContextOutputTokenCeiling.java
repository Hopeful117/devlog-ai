package com.hopeful117.devlogai.storycontextanalysis.usecase;

import com.hopeful117.devlogai.installationsetting.StoryContextAllowanceStore;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.OptionalInt;
import java.util.function.Supplier;

/**
 * Operational per-generation ceiling shared with the AI Engine through
 * {@code LLM_MAX_OUTPUT_TOKENS}. Core reads it before authorizing a request.
 * A value stored for the installation (Story 0327) takes precedence.
 */
@Component
public final class StoryContextOutputTokenCeiling {
    public static final int MINIMUM = 256;
    public static final int MAXIMUM = 32_768;

    private final String configuredValue;
    private final Supplier<OptionalInt> storedValue;

    @Autowired
    public StoryContextOutputTokenCeiling(
            @Value("${story-context.output-token-ceiling:}") String configuredValue,
            StoryContextAllowanceStore store) {
        this.configuredValue = configuredValue;
        this.storedValue = store::latest;
    }

    /** Configured value only. */
    public StoryContextOutputTokenCeiling(String configuredValue) {
        this.configuredValue = configuredValue;
        this.storedValue = OptionalInt::empty;
    }

    public Resolution resolve() {
        OptionalInt stored = storedValue.get();
        if (stored.isPresent()) {
            return new Resolution(true, stored.getAsInt(), null, null);
        }
        if (configuredValue == null || configuredValue.isBlank()) {
            return Resolution.invalid("BUDGET_OPERATIONAL_OUTPUT_LIMIT_MISSING",
                    "Operational Story Context output ceiling is not configured");
        }
        try {
            int value = Integer.parseInt(configuredValue.trim());
            if (value < MINIMUM || value > MAXIMUM) {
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
