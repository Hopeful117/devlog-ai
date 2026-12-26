package com.hopeful117.devlogai.retrieval.config;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * Story 0312: the document corpora that may be scheduled, queued and sent to an embedding
 * provider. Only ADRs are indexable, and their own flags still govern every trigger. There is
 * deliberately no property that adds Engineering Stories: that decision belongs to Story S3/S4.
 */
@Component
public class CorpusIndexingPolicy {

    public List<DocumentCorpus> indexable() {
        return List.of(DocumentCorpus.ADR);
    }
}
