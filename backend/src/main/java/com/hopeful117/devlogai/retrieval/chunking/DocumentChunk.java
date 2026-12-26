package com.hopeful117.devlogai.retrieval.chunking;

/**
 * One deterministic ADR chunk (Story 0269). Byte offsets refer to the
 * line-ending-normalized UTF-8 content. {@code embeddedText} is the exact text
 * sent for embedding (breadcrumb + content) and is never exposed as evidence.
 */
public record DocumentChunk(
        int ordinal,
        int startByte,
        int endByte,
        String breadcrumb,
        String embeddedText,
        String chunkHash) {
}
