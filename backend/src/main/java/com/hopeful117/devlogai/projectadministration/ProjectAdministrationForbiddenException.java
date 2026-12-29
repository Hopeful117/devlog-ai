package com.hopeful117.devlogai.projectadministration;

/** The caller is not the configured agent, or the installation has not enabled this path (ADR-095 D1). */
public class ProjectAdministrationForbiddenException extends RuntimeException {
    public ProjectAdministrationForbiddenException() {
        super("Project administration from the MCP client is not enabled on this installation. "
                + "The operator can use \"compose.sh projects\", or the owner the DevLog web interface.");
    }
}
