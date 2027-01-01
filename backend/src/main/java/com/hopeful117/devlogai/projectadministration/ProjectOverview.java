package com.hopeful117.devlogai.projectadministration;

import java.util.List;
import java.util.UUID;

/**
 * One line of the project list. {@code acceptedKnowledge} counts insights, decisions and engineering events.
 * {@code agentAccess} is the access stored in Core, in addition to the installation's configured list.
 * The list given to the agent shows its real access instead: both together.
 */
public record ProjectOverview(UUID id, String slug, String name, String status, boolean hasOwner,
                              long acceptedKnowledge, boolean agentAccess, List<Repository> repositories) {
    ProjectOverview withAgentAccess(boolean access) {
        return new ProjectOverview(id, slug, name, status, hasOwner, acceptedKnowledge, access, repositories);
    }

    /**
     * {@code followed}: active, on a project that is not archived. The installation may still pause all follow-up.
     * {@code adrRoot} and {@code storyRoot} are the document roots in effect (Story 0329).
     */
    public record Repository(UUID id, String name, String url, boolean active, boolean followed,
                             String adrRoot, String storyRoot) {
    }
}
