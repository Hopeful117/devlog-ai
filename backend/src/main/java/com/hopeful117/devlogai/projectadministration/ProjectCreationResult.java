package com.hopeful117.devlogai.projectadministration;

import java.util.UUID;

/** {@code followed} is false when the installation's automatic follow-up is off: the import must then be asked for. */
public record ProjectCreationResult(UUID projectId, String projectSlug, UUID sourceId, UUID operationId,
                                    boolean followed) {
}
