package com.hopeful117.devlogai.projectadministration;

import java.util.List;

/**
 * What a creation would do, before it is confirmed (ADR-096). {@code revision} is the remote head, shown but not
 * covered by {@code digest}: a commit pushed meanwhile must not cancel the operation. {@code ownerProjects} names the
 * future owner by the projects they already own. {@code decisionsOpen} is true when an installation setting already
 * lets the agent submit decisions for this slug. A null document root is the default one (Story 0329).
 */
public record ProjectCreationPlan(String name, String slug, String description, String repositoryUrl, String branch,
                                  String revision, List<String> ownerProjects, boolean followed,
                                  boolean adrExtractsSent, boolean decisionsOpen, String digest,
                                  String adrRoot, String storyRoot) {
}
