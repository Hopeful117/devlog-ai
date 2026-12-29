package com.hopeful117.devlogai.projectadministration;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** The texts are short enough for the dialog to show them whole. {@code branch} is required once confirmed. */
public record ClientProjectCreationRequest(
        @NotBlank @Size(max = 100) String name,
        @Size(max = 160) String description,
        @NotBlank @Size(max = 300) String repositoryUrl,
        @Size(max = 160) String branch,
        @Size(max = 64) String digest,
        boolean clientConfirmed) {

    ProjectCreation toCreation() {
        return new ProjectCreation(name, description, repositoryUrl, branch);
    }
}
