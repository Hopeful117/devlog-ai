package com.hopeful117.devlogai.repositorycontext;

import java.util.UUID;

/** The one source of the document roots of a repository source, read by every consumer (Story 0329). */
@FunctionalInterface
public interface DocumentRootsResolver {

    DocumentRootsResolver DEFAULTS = sourceId -> DocumentRoots.DEFAULT;

    DocumentRoots rootsFor(UUID sourceId);
}
