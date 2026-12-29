package com.hopeful117.devlogai.projectadministration;

/** What to create. {@code branch} is null when Core must read the default branch from the remote. */
public record ProjectCreation(String name, String description, String repositoryUrl, String branch) {
}
