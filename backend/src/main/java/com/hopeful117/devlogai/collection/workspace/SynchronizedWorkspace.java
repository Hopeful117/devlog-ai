package com.hopeful117.devlogai.collection.workspace;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;

public record SynchronizedWorkspace(
        UUID sourceId,
        Path path,
        String resolvedRevision,
        ReentrantLock sourceLock
) {
    public SynchronizedWorkspace(UUID sourceId, Path path, String resolvedRevision) {
        this(sourceId, path, resolvedRevision, null);
    }

    /**
     * Read from the managed checkout while it still represents this revision.
     * Synchronizations of the same source cannot change the checkout during the read.
     */
    public <T> T readPinned(Supplier<T> read, Supplier<T> unavailable) {
        if (sourceLock == null) return read.get();
        sourceLock.lock();
        try {
            if (!resolvedRevision.equals(Files.readString(path.resolve(".git/HEAD")).strip())) {
                return unavailable.get();
            }
            return read.get();
        } catch (IOException failure) {
            return unavailable.get();
        } finally {
            sourceLock.unlock();
        }
    }
}
