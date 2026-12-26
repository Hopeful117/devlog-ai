package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.retrieval.chunking.DocumentChunk;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.retrieval.chunking.StoryMarkdownChunker;

import java.util.Arrays;
import java.util.List;
import java.util.Optional;
import java.util.function.BiFunction;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Core-owned descriptor of a category of Git-versioned Markdown documents (ADR-080 D17, Story 0311).
 * It covers repository documents only; it is not a model for other DevLog knowledge.
 */
public enum DocumentCorpus {
    ADR("docs/decisions", "ADR", "ADR_DOCUMENT", Pattern.compile("docs/decisions/ADR-(\\d{3,})\\.md"),
            Pattern.compile("(?s)(?:.*/)?ADR-\\d{3,}\\.md"),
            AdrMarkdownChunker.VERSION, AdrMarkdownChunker::chunk, "ADR-"),
    ENGINEERING_STORY("docs/stories", "STORY", "STORY_DOCUMENT",
            Pattern.compile("docs/stories/(\\d{4,})-[^/]+/story\\.md"), null,
            StoryMarkdownChunker.VERSION, StoryMarkdownChunker::chunk, "Story ");

    private final String root;
    private final String reasonPrefix;
    private final String evidenceKind;
    private final Pattern path;
    private final Pattern claimed;
    private final String chunkerVersion;
    private final BiFunction<String, String, List<DocumentChunk>> chunker;
    private final String titlePrefix;

    DocumentCorpus(String root, String reasonPrefix, String evidenceKind, Pattern path, Pattern claimed,
            String chunkerVersion, BiFunction<String, String, List<DocumentChunk>> chunker, String titlePrefix) {
        this.root = root;
        this.reasonPrefix = reasonPrefix;
        this.evidenceKind = evidenceKind;
        this.path = path;
        this.claimed = claimed == null ? path : claimed;
        this.chunkerVersion = chunkerVersion;
        this.chunker = chunker;
        this.titlePrefix = titlePrefix;
    }

    public String root() {
        return root;
    }

    /** Prefix of omission reasons, for example {@code ADR_INDEX_BYTE_LIMIT}. */
    public String reasonPrefix() {
        return reasonPrefix;
    }

    public String evidenceKind() {
        return evidenceKind;
    }

    /** The document number, or empty when the path does not belong to this corpus. */
    public Optional<String> documentNumber(String relativePath) {
        if (relativePath == null) return Optional.empty();
        Matcher matcher = path.matcher(relativePath);
        return matcher.matches() ? Optional.of(matcher.group(1)) : Optional.empty();
    }

    /**
     * Whether a Git entry under the root presents itself as a document of this corpus. A claimed
     * entry that is not a regular file at an eligible path refuses the whole inventory.
     */
    public boolean claims(String relativePath) {
        return claimed.matcher(relativePath).matches();
    }

    /** Version bound to every chunk hash and index generation of this corpus. */
    public String chunkerVersion() {
        return chunkerVersion;
    }

    public List<DocumentChunk> chunk(String documentNumber, String content) {
        return chunker.apply(documentNumber, content);
    }

    /** Title of an indexed document, for example {@code ADR-080} or {@code Story 0312}. */
    public String documentTitle(String documentNumber) {
        return titlePrefix + documentNumber;
    }

    /** Queue type of the job that inventories this corpus. */
    public String inventoryJobType() {
        return reasonPrefix + "_INVENTORY";
    }

    /** Queue type of one document job; also the source type of its indexed row. */
    public String documentJobType() {
        return evidenceKind;
    }

    public List<String> jobTypes() {
        return List.of(inventoryJobType(), documentJobType());
    }

    /** The corpus that owns a queue job, or empty for project-wide knowledge. */
    public static Optional<DocumentCorpus> ofJobType(String jobType) {
        return Arrays.stream(values()).filter(corpus -> corpus.jobTypes().contains(jobType)).findFirst();
    }
}
