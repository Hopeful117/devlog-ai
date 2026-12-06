package com.hopeful117.devlogai.collection.workspace;

import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.projectfreshness.SourceRevisionUnavailableException;

public interface WorkspaceManager {

    SynchronizedWorkspace synchronize(Source source, String targetRevision);

    ResolvedSourceRevision resolveCurrentRevision(Source source);

    /** A local checkout only: no clone, fetch, checkout or synchronization. */
    default SynchronizedWorkspace openDocumentaryCheckout(Source source, String revision) {
        throw new SourceRevisionUnavailableException(source.getId(), null);
    }
}
