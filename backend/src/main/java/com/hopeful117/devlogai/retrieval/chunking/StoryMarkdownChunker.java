package com.hopeful117.devlogai.retrieval.chunking;

import java.util.List;

/**
 * Versioned chunker for Engineering Story documents (Story 0311, ADR-080 D20): the ADR chunking
 * rules with a {@code Story NNNN — title › section} breadcrumb.
 */
public final class StoryMarkdownChunker {

    public static final String VERSION = "story-markdown-v1";

    private StoryMarkdownChunker() {
    }

    public static List<DocumentChunk> chunk(String storyNumber, String content) {
        if (storyNumber == null || !storyNumber.matches("\\d{4,}")) {
            throw new IllegalArgumentException("Story number is invalid");
        }
        return MarkdownChunking.chunk(VERSION, "Story " + storyNumber, content);
    }
}
