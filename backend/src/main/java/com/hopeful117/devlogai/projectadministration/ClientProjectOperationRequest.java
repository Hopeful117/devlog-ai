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
        boolean clientConfirmed,
        @Size(max = 260) String adrRoot,
        @Size(max = 260) String storyRoot) {

    public ClientProjectOperationRequest(ProjectOperation operation, String projectSlug, UUID sourceId, String digest,
                                         boolean clientConfirmed) {
        this(operation, projectSlug, sourceId, digest, clientConfirmed, null, null);
    }

    boolean setsRoots() {
        return operation == ProjectOperation.SET_DOCUMENT_ROOTS;
    }
}
