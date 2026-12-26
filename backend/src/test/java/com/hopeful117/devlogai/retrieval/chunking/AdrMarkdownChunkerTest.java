package com.hopeful117.devlogai.retrieval.chunking;

import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AdrMarkdownChunkerTest {

    private static final String SMALL = """
            # ADR-900 — Retrieval boundary

            ## Status

            Accepted.

            ## Decision

            Java Core owns retrieval.
            """;

    @Test
    void smallAdrIsOneChunkWithTitleBreadcrumbAndFullContent() {
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("900", SMALL);

        assertThat(chunks).hasSize(1);
        DocumentChunk chunk = chunks.getFirst();
        assertThat(chunk.breadcrumb()).isEqualTo("ADR-900 — ADR-900 — Retrieval boundary");
        assertThat(chunk.embeddedText()).isEqualTo(chunk.breadcrumb() + "\n\n" + SMALL);
        assertThat(chunk.startByte()).isZero();
        assertThat(chunk.endByte()).isEqualTo(SMALL.getBytes(StandardCharsets.UTF_8).length);
    }

    /** Golden pin of adr-markdown-v1: changing any rule must change VERSION. */
    @Test
    void goldenFixtureIsPinned() {
        StringBuilder adr = new StringBuilder("# Golden title\n\nIntro.\n\n");
        for (int section = 1; section <= 4; section++) {
            adr.append("## Section ").append(section).append("\n\n");
            adr.append(("Paragraph " + section + " é ").repeat(150)).append("\n\n");
            adr.append("### Detail ").append(section).append("\n\n");
            adr.append("Detail text.\n\n");
        }
        adr.append("## Oversized\n\n");
        for (int paragraph = 0; paragraph < 12; paragraph++) {
            adr.append(("Long sentence " + paragraph + ". ").repeat(40)).append("\n\n");
        }
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("901", adr.toString());

        assertThat(AdrMarkdownChunker.VERSION).isEqualTo("adr-markdown-v1");
        assertThat(chunks).extracting(DocumentChunk::breadcrumb).containsExactly(
                "ADR-901 — Golden title",
                "ADR-901 — Golden title › Section 3",
                "ADR-901 — Golden title › Oversized",
                "ADR-901 — Golden title › Oversized");
        assertThat(chunks).extracting(DocumentChunk::startByte).containsExactly(0, 4612, 9200, 13988);
        assertThat(chunks.getLast().endByte()).isEqualTo(17478);
        assertThat(DocumentChunkPlan.digest(AdrMarkdownChunker.VERSION, java.util.Map.of(new java.util.UUID(0, 1), chunks)))
                .isEqualTo(GOLDEN_DIGEST);
    }

    static final String GOLDEN_DIGEST = "6f59b9b57b475c3a32c322b6dfd7b97c197f6199c7de2db310e46971681218b5";

    @Test
    void isDeterministicAndNormalizesLineEndingsOnly() {
        String crlf = SMALL.replace("\n", "\r\n");

        assertThat(AdrMarkdownChunker.chunk("900", crlf)).isEqualTo(AdrMarkdownChunker.chunk("900", SMALL));
        assertThat(AdrMarkdownChunker.chunk("900", SMALL)).isEqualTo(AdrMarkdownChunker.chunk("900", SMALL));
    }

    @Test
    void headingsInsideFencedCodeDoNotSplitSections() {
        String adr = "# T\n\n## Real\n\n```markdown\n## Not a heading\n```\n\n" + "x ".repeat(10);
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("902", adr);

        assertThat(chunks).hasSize(1);
        assertThat(chunks.getFirst().embeddedText()).contains("## Not a heading");
    }

    @Test
    void levelFourHeadingsDoNotStartSections() {
        String adr = "# T\n\n" + ("## A\n\n" + "a".repeat(3000) + "\n\n#### deep\n\n" + "b".repeat(3000) + "\n\n");
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("903", adr);

        assertThat(chunks).allSatisfy(chunk -> assertThat(chunk.breadcrumb()).doesNotContain("deep"));
    }

    @Test
    void adversarialInputsStayWithinByteBoundAndCoverContent() {
        List<String> inputs = List.of(
                "# Big\n\n" + "word ".repeat(20_000),                     // 100 KB single paragraph
                "# Code\n\n```\n" + "line of code\n".repeat(8_000) + "```\n", // huge fence
                "# Multibyte\n\n" + "éàü漢字🙂".repeat(6_000),               // no breaks, multi-byte
                "# Lines\n\n" + "short\n".repeat(20_000),
                "#" + "#".repeat(2) + " " + "h".repeat(9_000) + "\n\nbody",   // giant heading line
                "no heading at all\n\n" + "z".repeat(12_000));
        for (String input : inputs) {
            List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("904", input);
            byte[] normalized = AdrMarkdownChunker.normalize(input).getBytes(StandardCharsets.UTF_8);
            StringBuilder rebuilt = new StringBuilder();
            int expectedStart = 0;
            for (DocumentChunk chunk : chunks) {
                assertThat(chunk.embeddedText().getBytes(StandardCharsets.UTF_8).length)
                        .isLessThanOrEqualTo(AdrMarkdownChunker.TARGET_CHUNK_BYTES)
                        .isLessThanOrEqualTo(AdrMarkdownChunker.MAX_TEXT_BYTES);
                assertThat(chunk.startByte()).isEqualTo(expectedStart);
                rebuilt.append(new String(normalized, chunk.startByte(),
                        chunk.endByte() - chunk.startByte(), StandardCharsets.UTF_8));
                expectedStart = chunk.endByte();
            }
            assertThat(expectedStart).isEqualTo(normalized.length);
            assertThat(rebuilt.toString()).isEqualTo(AdrMarkdownChunker.normalize(input));
        }
    }

    @Test
    void geminiDocumentPrefixStillFitsTheHardBound() {
        String geminiDocumentPrefix = "title: none | text: ";
        List<DocumentChunk> chunks = AdrMarkdownChunker.chunk("905", "# T\n\n" + "é".repeat(50_000));

        assertThat(chunks).allSatisfy(chunk -> assertThat(
                (geminiDocumentPrefix + chunk.embeddedText()).getBytes(StandardCharsets.UTF_8).length)
                .isLessThanOrEqualTo(AdrMarkdownChunker.MAX_TEXT_BYTES));
    }

    @Test
    void rejectsEmptyDocumentsAndInvalidNumbers() {
        assertThatThrownBy(() -> AdrMarkdownChunker.chunk("906", "  \n\n"))
                .isInstanceOf(IllegalStateException.class);
        assertThatThrownBy(() -> AdrMarkdownChunker.chunk("6", "# T"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void chunkHashChangesWithContentAndBindsTheVersion() {
        DocumentChunk original = AdrMarkdownChunker.chunk("907", "# T\n\nA").getFirst();
        DocumentChunk edited = AdrMarkdownChunker.chunk("907", "# T\n\nB").getFirst();

        assertThat(original.chunkHash()).isNotEqualTo(edited.chunkHash());
        assertThat(original.chunkHash()).isEqualTo(
                AdrMarkdownChunker.sha256(AdrMarkdownChunker.VERSION + "\n" + original.embeddedText()));
    }
}
