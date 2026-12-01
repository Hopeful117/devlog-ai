package com.hopeful117.devlogai.retrieval.event;

import java.util.UUID;

/**
 * Legacy compatibility event. ADR indexing is now driven only by the
 * repository-sync inventory queue; publishing this event does not index data.
 */
@Deprecated
public record AdrDocumentProcessedEvent(
        UUID projectId,
        UUID sourceId,
        String path,
        String title,
        String content
) {}
