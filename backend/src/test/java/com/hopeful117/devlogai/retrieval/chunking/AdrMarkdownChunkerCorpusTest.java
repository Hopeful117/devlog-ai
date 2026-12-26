package com.hopeful117.devlogai.retrieval.chunking;

import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Invariants of adr-markdown-v1 over the repository's real ADR corpus
 * (Story 0269 AC1/AC2). Pins invariants, not counts, so adding an ADR does not
 * break the build; the algorithm itself is pinned by the golden fixture.
 */
class AdrMarkdownChunkerCorpusTest {

    private static final Pattern NAME = Pattern.compile("ADR-(\\d{3,})\\.md");

    @Test
    void everyRealAdrChunksDeterministicallyWithinBoundsAndBudgets() throws IOException {
        Path decisions = Path.of("..", "docs", "decisions");
        assertThat(decisions).isDirectory();
        int total = 0;
        int documents = 0;
        try (var files = Files.list(decisions)) {
            for (Path file : files.sorted().toList()) {
                Matcher name = NAME.matcher(file.getFileName().toString());
                if (!name.matches()) continue;
                String content = Files.readString(file, StandardCharsets.UTF_8);
                List<DocumentChunk> chunks = AdrMarkdownChunker.chunk(name.group(1), content);
                assertThat(AdrMarkdownChunker.chunk(name.group(1), content)).isEqualTo(chunks);
                assertThat(chunks).isNotEmpty().allSatisfy(chunk -> assertThat(
                        chunk.embeddedText().getBytes(StandardCharsets.UTF_8).length)
                        .isLessThanOrEqualTo(AdrMarkdownChunker.TARGET_CHUNK_BYTES));
                assertThat(chunks.getLast().endByte()).isEqualTo(
                        AdrMarkdownChunker.normalize(content).getBytes(StandardCharsets.UTF_8).length);
                assertThat(chunks.size()).as(file.toString()).isLessThanOrEqualTo(32);
                total += chunks.size();
                documents++;
            }
        }
        assertThat(documents).isGreaterThan(80);
        assertThat(total).isLessThanOrEqualTo(400);
        System.out.println("[Story 0269] ADR corpus documents=" + documents + " chunks=" + total);
    }
}
