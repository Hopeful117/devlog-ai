package com.hopeful117.devlogai.projectadministration;

/**
 * What to create. {@code branch} is null when Core must read the default branch from the remote. A null document
 * root keeps the default one (Story 0329).
 */
public record ProjectCreation(String name, String description, String repositoryUrl, String branch,
                              String adrRoot, String storyRoot) {
    public ProjectCreation(String name, String description, String repositoryUrl, String branch) {
        this(name, description, repositoryUrl, branch, null, null);
    }
}
