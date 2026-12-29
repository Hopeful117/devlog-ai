package com.hopeful117.devlogai.projectadministration;

import java.util.Map;

/**
 * What an operation would do, before it is confirmed. {@code inventory} names the rows of the project by kind;
 * {@code changes} is false when the project is already in the requested state; {@code digest} binds the
 * confirmation to exactly this state.
 */
public record ProjectOperationPlan(ProjectOperation operation, ProjectOverview project,
                                   ProjectOverview.Repository repository, Map<String, Long> inventory,
                                   boolean changes, String digest) {
}
