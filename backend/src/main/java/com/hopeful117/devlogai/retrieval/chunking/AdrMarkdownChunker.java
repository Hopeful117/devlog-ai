package com.hopeful117.devlogai.retrieval.chunking;

import java.util.List;

/**
 * Deterministic, versioned Markdown chunker for ADR documents (Story 0269 D1/D2,
 * ADR-080 D14).
 *
 * <p>A pure function of (content, {@link #VERSION}). Any change to the rules
 * below requires a new version, which forces a new ADR index generation.
 *
 * <ol>
 *   <li>Normalize CRLF and lone CR line endings to LF; nothing else.</li>
 *   <li>Split at ATX headings of levels 1–3 outside fenced code blocks.</li>
 *   <li>Pack consecutive sections greedily up to the byte bound.</li>
 *   <li>Split oversized sections at the last blank line, else the last newline,
 *       else the last code-point boundary under the bound.</li>
 *   <li>Prefix each chunk with a breadcrumb {@code ADR-NNN — title › section}.</li>
 *   <li>No overlap.</li>
 * </ol>
 *
 * <p>The bound is expressed in UTF-8 bytes, not tokens: a byte-level subword
 * tokenizer cannot emit more tokens than input bytes (plus a few special
 * tokens), so {@link #MAX_TEXT_BYTES} stays below the provider's 8,192-token
 * limit without guessing a tokenizer (Story 0266).
 */
public final class AdrMarkdownChunker {

    public static final String VERSION = "adr-markdown-v1";
    /** Hard bound for any embedded text, including breadcrumb and provider role prefix. */
    public static final int MAX_TEXT_BYTES = MarkdownChunking.MAX_TEXT_BYTES;
    /** Bound for breadcrumb + separator + content; leaves headroom for the adapter prefix. */
    public static final int TARGET_CHUNK_BYTES = MarkdownChunking.TARGET_CHUNK_BYTES;

    private AdrMarkdownChunker() {
    }

    public static String normalize(String content) {
        return MarkdownChunking.normalize(content);
    }

    public static List<DocumentChunk> chunk(String adrNumber, String content) {
        if (adrNumber == null || !adrNumber.matches("\\d{3,}")) {
            throw new IllegalArgumentException("ADR number is invalid");
        }
        return MarkdownChunking.chunk(VERSION, "ADR-" + adrNumber, content);
    }

    public static String sha256(String value) {
        return MarkdownChunking.sha256(value);
    }
}
