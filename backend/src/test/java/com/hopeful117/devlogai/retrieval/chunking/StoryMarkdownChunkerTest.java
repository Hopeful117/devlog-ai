package com.hopeful117.devlogai.retrieval.chunking;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class StoryMarkdownChunkerTest {
    private static final String CONTENT = "# Title\n\n## Objective\n\nText\n";

    @Test
    void usesItsOwnVersionAndBreadcrumb() {
        DocumentChunk chunk = StoryMarkdownChunker.chunk("0311", CONTENT).getFirst();

        assertThat(chunk.breadcrumb()).isEqualTo("Story 0311 — Title");
        assertThat(chunk.chunkHash()).isEqualTo(
                AdrMarkdownChunker.sha256("story-markdown-v1\n" + chunk.embeddedText()));
        assertThatThrownBy(() -> StoryMarkdownChunker.chunk("31", CONTENT))
                .isInstanceOf(IllegalArgumentException.class);
    }

    /** Pins adr-markdown-v1: a different hash would invalidate every stored ADR vector. */
    @Test
    void adrOutputIsUnchangedByTheSharedCore() {
        DocumentChunk chunk = AdrMarkdownChunker.chunk("311", CONTENT).getFirst();

        assertThat(chunk.embeddedText()).isEqualTo("ADR-311 — Title\n\n" + CONTENT);
        assertThat(chunk.chunkHash()).isEqualTo(
                AdrMarkdownChunker.sha256("adr-markdown-v1\n" + chunk.embeddedText()));
    }
}
