package com.hopeful117.devlogai.projectadministration;

import java.util.List;
import java.util.UUID;

/** One line of the project list. {@code acceptedKnowledge} counts insights, decisions and engineering events. */
public record ProjectOverview(UUID id, String slug, String name, String status, boolean hasOwner,
                              long acceptedKnowledge, List<Repository> repositories) {
    /** {@code followed}: active, on a project that is not archived. The installation may still pause all follow-up. */
    public record Repository(UUID id, String name, String url, boolean active, boolean followed) {
    }
}
