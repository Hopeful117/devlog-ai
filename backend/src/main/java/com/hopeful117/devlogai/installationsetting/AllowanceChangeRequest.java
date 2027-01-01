package com.hopeful117.devlogai.installationsetting;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;

/** {@code expectedValue} is the value the caller saw; a change made meanwhile is refused. */
public record AllowanceChangeRequest(
        @NotNull @Min(256) @Max(32_768) Integer value,
        Integer expectedValue) { }
