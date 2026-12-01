package com.hopeful117.devlogai.retrieval.chunking;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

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
    public static final int MAX_TEXT_BYTES = 6000;
    /** Bound for breadcrumb + separator + content; leaves headroom for the adapter prefix. */
    public static final int TARGET_CHUNK_BYTES = 5500;
    static final int MAX_BREADCRUMB_BYTES = 300;
    static final String SEPARATOR = "\n\n";
    private static final String CRUMB_JOIN = " › ";

    private static final Pattern HEADING = Pattern.compile("^ {0,3}(#{1,3})[ \\t]+(.*?)(?:[ \\t]+#+)?[ \\t]*$");
    private static final Pattern EMPTY_HEADING = Pattern.compile("^ {0,3}(#{1,3})[ \\t]*$");
    private static final Pattern FENCE = Pattern.compile("^ {0,3}(`{3,}|~{3,})");

    private AdrMarkdownChunker() {
    }

    public static String normalize(String content) {
        return content.replace("\r\n", "\n").replace('\r', '\n');
    }

    public static List<AdrChunk> chunk(String adrNumber, String content) {
        if (adrNumber == null || !adrNumber.matches("\\d{3,}")) {
            throw new IllegalArgumentException("ADR number is invalid");
        }
        String normalized = normalize(content == null ? "" : content);
        if (normalized.isBlank()) {
            throw new IllegalStateException("ADR document is empty: ADR-" + adrNumber);
        }
        byte[] bytes = normalized.getBytes(StandardCharsets.UTF_8);
        List<Section> sections = sections(normalized, bytes.length);
        String title = sections.stream().filter(section -> section.level() == 1)
                .map(Section::heading).findFirst().orElse("ADR-" + adrNumber);

        List<AdrChunk> chunks = new ArrayList<>();
        int index = 0;
        while (index < sections.size()) {
            Section first = sections.get(index);
            String breadcrumb = breadcrumb(adrNumber, title, first.path());
            int capacity = TARGET_CHUNK_BYTES - utf8Length(breadcrumb) - SEPARATOR.length();
            int start = first.start();
            int end = first.end();
            int next = index + 1;
            while (next < sections.size() && sections.get(next).end() - start <= capacity) {
                end = sections.get(next).end();
                next++;
            }
            if (end - start <= capacity) {
                chunks.add(build(chunks.size(), start, end, breadcrumb, bytes));
            } else {
                // A single section larger than the capacity: split it.
                int cursor = start;
                while (cursor < end) {
                    int cut = end - cursor <= capacity ? end : cut(bytes, cursor, cursor + capacity);
                    chunks.add(build(chunks.size(), cursor, cut, breadcrumb, bytes));
                    cursor = cut;
                }
            }
            index = next;
        }
        verify(chunks, bytes.length);
        return List.copyOf(chunks);
    }

    private static List<Section> sections(String normalized, int totalBytes) {
        List<Section> sections = new ArrayList<>();
        String[] path = new String[4];
        int sectionStart = 0;
        int sectionLevel = 0;
        List<String> sectionPath = List.of();
        String sectionHeading = null;
        String fence = null;
        int offset = 0;
        for (String line : normalized.split("\n", -1)) {
            int lineBytes = utf8Length(line);
            Matcher fenceMatcher = FENCE.matcher(line);
            if (fence == null && fenceMatcher.find()) {
                fence = fenceMatcher.group(1);
            } else if (fence != null && fenceMatcher.find()
                    && fenceMatcher.group(1).charAt(0) == fence.charAt(0)
                    && fenceMatcher.group(1).length() >= fence.length()
                    && line.trim().length() == fenceMatcher.group(1).length()) {
                fence = null;
            } else if (fence == null) {
                Matcher heading = HEADING.matcher(line);
                Matcher empty = EMPTY_HEADING.matcher(line);
                boolean isHeading = heading.matches() || empty.matches();
                if (isHeading && offset > sectionStart) {
                    sections.add(new Section(sectionStart, offset, sectionLevel, sectionHeading, sectionPath));
                    sectionStart = offset;
                }
                if (isHeading) {
                    int level = heading.matches() ? heading.group(1).length() : empty.group(1).length();
                    String text = heading.matches() ? heading.group(2).trim() : "";
                    path[level] = text;
                    for (int deeper = level + 1; deeper < path.length; deeper++) path[deeper] = null;
                    List<String> current = new ArrayList<>();
                    for (int level2 = 2; level2 <= level; level2++) {
                        if (path[level2] != null && !path[level2].isEmpty()) current.add(path[level2]);
                    }
                    sectionLevel = level;
                    sectionHeading = text;
                    sectionPath = List.copyOf(current);
                }
            }
            offset += lineBytes + 1;
        }
        if (totalBytes > sectionStart) {
            sections.add(new Section(sectionStart, totalBytes, sectionLevel, sectionHeading, sectionPath));
        }
        return sections;
    }

    /**
     * Cut in (from, limit]: the last blank line, else the last newline, else the
     * last code-point boundary. Line-based cuts must fall in the second half of
     * the window so a stray early blank line cannot produce a tiny chunk.
     */
    static int cut(byte[] bytes, int from, int limit) {
        int floor = from + (limit - from) / 2;
        for (int position = limit; position > Math.max(floor, from + 1); position--) {
            if (bytes[position - 1] == '\n' && bytes[position - 2] == '\n') return position;
        }
        for (int position = limit; position > Math.max(floor, from); position--) {
            if (bytes[position - 1] == '\n') return position;
        }
        int position = limit;
        while (position > from && (bytes[position] & 0xC0) == 0x80) position--;
        if (position <= from) {
            throw new IllegalStateException("ADR chunk boundary could not be placed");
        }
        return position;
    }

    private static AdrChunk build(int ordinal, int start, int end, String breadcrumb, byte[] bytes) {
        String content = new String(bytes, start, end - start, StandardCharsets.UTF_8);
        String embedded = breadcrumb + SEPARATOR + content;
        return new AdrChunk(ordinal, start, end, breadcrumb, embedded, sha256(VERSION + "\n" + embedded));
    }

    private static void verify(List<AdrChunk> chunks, int totalBytes) {
        int expectedStart = 0;
        for (AdrChunk chunk : chunks) {
            if (chunk.startByte() != expectedStart || chunk.endByte() <= chunk.startByte()) {
                throw new IllegalStateException("ADR chunks are not contiguous");
            }
            int size = utf8Length(chunk.embeddedText());
            if (size > TARGET_CHUNK_BYTES || size > MAX_TEXT_BYTES) {
                throw new IllegalStateException("ADR chunk exceeds the byte bound");
            }
            expectedStart = chunk.endByte();
        }
        if (expectedStart != totalBytes) {
            throw new IllegalStateException("ADR chunks do not cover the document");
        }
    }

    static String breadcrumb(String adrNumber, String title, List<String> path) {
        StringBuilder crumb = new StringBuilder("ADR-").append(adrNumber).append(" — ").append(title);
        for (String part : path) crumb.append(CRUMB_JOIN).append(part);
        return truncateUtf8(crumb.toString().replace('\n', ' '), MAX_BREADCRUMB_BYTES);
    }

    private static String truncateUtf8(String value, int maxBytes) {
        byte[] bytes = value.getBytes(StandardCharsets.UTF_8);
        if (bytes.length <= maxBytes) return value;
        int end = maxBytes;
        while (end > 0 && (bytes[end] & 0xC0) == 0x80) end--;
        return new String(bytes, 0, end, StandardCharsets.UTF_8);
    }

    static int utf8Length(String value) {
        return value.getBytes(StandardCharsets.UTF_8).length;
    }

    public static String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 is unavailable", impossible);
        }
    }

    private record Section(int start, int end, int level, String heading, List<String> path) {
    }
}
