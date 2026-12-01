package com.hopeful117.devlogai.projectfreshness;

import java.util.UUID;

public record RepositoryRevisionIngestedEvent(
        UUID projectId,
        UUID sourceId,
        String ingestedRevision
) {}
