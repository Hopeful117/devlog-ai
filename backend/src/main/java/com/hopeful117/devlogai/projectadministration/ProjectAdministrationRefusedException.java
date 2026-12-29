package com.hopeful117.devlogai.projectadministration;

/** Nothing was changed; the message says why and is safe to show. */
public class ProjectAdministrationRefusedException extends RuntimeException {
    public ProjectAdministrationRefusedException(String reason) {
        super("Nothing was changed: " + reason);
    }
}
