package com.hopeful117.devlogai.retrieval.config;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * Story 0312: the document corpora that may be scheduled, queued and sent to an embedding provider.
 * ADRs are always listed; their own flags govern every trigger. Engineering Stories need
 * {@code devlog.retrieval.story-indexing.enabled} (Story 0313). That flag is a technical barrier:
 * sending Stories also requires a recorded human authorization (ADR-080 D20).
 */
@Component
public class CorpusIndexingPolicy {

    private final List<DocumentCorpus> indexable;

    public CorpusIndexingPolicy(@Value("${devlog.retrieval.story-indexing.enabled:false}") boolean storiesEnabled) {
        this.indexable = storiesEnabled
                ? List.of(DocumentCorpus.ADR, DocumentCorpus.ENGINEERING_STORY)
                : List.of(DocumentCorpus.ADR);
    }

    public List<DocumentCorpus> indexable() {
        return indexable;
    }
}
