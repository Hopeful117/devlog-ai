package com.hopeful117.devlogai.projectadministration;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.UUID;

/** {@code digest} comes from the preview. {@code clientConfirmed} is false for a preview. */
public record ClientProjectOperationRequest(
        @NotNull ProjectOperation operation,
        @NotBlank @Size(max = 100) String projectSlug,
        UUID sourceId,
        @Size(max = 64) String digest,
        boolean clientConfirmed) {
}
