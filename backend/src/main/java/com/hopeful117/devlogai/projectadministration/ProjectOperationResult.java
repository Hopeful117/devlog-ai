package com.hopeful117.devlogai.projectadministration;

import java.util.List;
import java.util.UUID;

/**
 * {@code operationId} is null when nothing had to change. {@code remainingCopies} are the managed local copies of
 * the deleted project's repositories still on Core's disk; the Git repositories themselves are never touched.
 */
public record ProjectOperationResult(ProjectOperation operation, String projectSlug, UUID operationId,
                                     boolean changed, List<String> remainingCopies) {
}
