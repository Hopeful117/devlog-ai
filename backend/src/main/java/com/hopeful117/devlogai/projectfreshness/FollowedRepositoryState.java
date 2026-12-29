package com.hopeful117.devlogai.projectfreshness;

import java.util.Optional;
import java.util.UUID;

/** The facts about a followed repository that the freshness checkpoint does not store. Read-only. */
public interface FollowedRepositoryState {

    /** Whether observing the repository has failed for so long that a person should look at it. */
    boolean observationNeedsAttention(UUID sourceId);

    /** Whether the ADR index is expected to follow the repository. */
    boolean adrIndexEnabled();

    /**
     * Latest known revision whose ADR content the active index covers: the imported revision when the
     * content is the same, otherwise the revision the index was built on. Empty without a usable index.
     */
    Optional<String> adrIndexedRevision(UUID projectId, UUID sourceId, String importedRevision);
}
