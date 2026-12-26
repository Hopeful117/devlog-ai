package com.hopeful117.devlogai.repositorycontext;

import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Core-owned descriptor of a category of Git-versioned Markdown documents (ADR-080 D17, Story 0311).
 * It covers repository documents only; it is not a model for other DevLog knowledge.
 */
public enum DocumentCorpus {
    ADR("docs/decisions", "ADR", "ADR_DOCUMENT", Pattern.compile("docs/decisions/ADR-(\\d{3,})\\.md")),
    ENGINEERING_STORY("docs/stories", "STORY", "STORY_DOCUMENT",
            Pattern.compile("docs/stories/(\\d{4,})-[^/]+/story\\.md"));

    private final String root;
    private final String reasonPrefix;
    private final String evidenceKind;
    private final Pattern path;

    DocumentCorpus(String root, String reasonPrefix, String evidenceKind, Pattern path) {
        this.root = root;
        this.reasonPrefix = reasonPrefix;
        this.evidenceKind = evidenceKind;
        this.path = path;
    }

    public String root() {
        return root;
    }

    /** Prefix of omission reasons, for example {@code ADR_INDEX_BYTE_LIMIT}. */
    String reasonPrefix() {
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
}
