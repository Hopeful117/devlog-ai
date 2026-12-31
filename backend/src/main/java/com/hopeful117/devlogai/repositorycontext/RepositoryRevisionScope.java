package com.hopeful117.devlogai.repositorycontext;

import java.nio.file.Path;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

/**
 * Immutable repository snapshot scope for a single SCA execution.
 * Resolved once, propagated to all repository-context consumers.
 * Prevents independent source/revision resolution by participating collectors.
 *
 * <p>{@code storyId} is the Story the request is explicitly scoped to, or {@code null} for a request
 * without a Story (Story 0274 D1): collectors must not infer a Story scope from the project Story list.
 */
public record RepositoryRevisionScope(
        UUID projectId,
        UUID sourceId,
        String resolvedRevision,
        Path workspacePath,
        String revisionSource,
        UUID storyId,
        List<String> missingRequestedFiles
) {
    public RepositoryRevisionScope(UUID projectId, UUID sourceId, String resolvedRevision,
                                   Path workspacePath, String revisionSource, UUID storyId) {
        this(projectId, sourceId, resolvedRevision, workspacePath, revisionSource, storyId, List.of());
    }

    public RepositoryRevisionScope(UUID projectId, UUID sourceId, String resolvedRevision,
                                   Path workspacePath, String revisionSource) {
        this(projectId, sourceId, resolvedRevision, workspacePath, revisionSource, null, List.of());
    }

    public RepositoryRevisionScope {
        Objects.requireNonNull(projectId, "projectId");
        Objects.requireNonNull(sourceId, "sourceId");
        Objects.requireNonNull(resolvedRevision, "resolvedRevision");
        Objects.requireNonNull(revisionSource, "revisionSource");
        if (resolvedRevision.isBlank()) {
            throw new IllegalArgumentException("resolvedRevision must not be blank");
        }
        if (revisionSource.isBlank()) {
            throw new IllegalArgumentException("revisionSource must not be blank");
        }
        if (workspacePath != null) {
            workspacePath = workspacePath.toAbsolutePath().normalize();
        }
        missingRequestedFiles = missingRequestedFiles == null ? List.of() : List.copyOf(missingRequestedFiles);
    }

    public static final String SOURCE_REQUESTED = "REQUESTED_REVISION";
    public static final String SOURCE_STORY_TARGET = "STORY_TARGET_COMMIT";
    public static final String SOURCE_ANALYSIS_TARGET = "ANALYSIS_TARGET_REVISION";
    public static final String SOURCE_CURRENT_REVISION = "SOURCE_CURRENT_REVISION";
    public static final String SOURCE_HEAD = "HEAD";
}
