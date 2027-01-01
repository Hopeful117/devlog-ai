package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * Question-driven ADR discovery (Story 0260) over the ADR {@link DocumentCorpus}.
 *
 * <p>The index is only a locator. Candidate bodies are always re-read from the
 * pinned workspace by {@link SecureRepositoryContentReader} before becoming
 * evidence.</p>
 */
@Component
public class AdrDocumentDiscoveryIndex {
    private final CorpusLexicalIndex index;

    public AdrDocumentDiscoveryIndex(SecureRepositoryContentReader contentReader) {
        this.index = new CorpusLexicalIndex(DocumentCorpus.ADR, contentReader);
    }

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        index.setDocumentRoots(documentRoots);
    }

    /** Searches the exact project/source/revision inventory. */
    public SearchResult search(RepositoryRevisionScope scope, SynchronizedWorkspace workspace, String question) {
        CorpusLexicalIndex.SearchResult result = index.search(scope, workspace, question);
        return new SearchResult(result.hits().stream()
                .map(hit -> new Hit(hit.path(), hit.number(), hit.relevance(), hit.matchedTerms()))
                .toList(), result.complete(), result.omissionReason(), result.indexBuilt(),
                result.indexedDocumentCount(), result.questionTerms(),
                result.warnings());
    }

    /** Distinct non-stop-word question terms, as used for scoring (Story 0275 D1). */
    static int questionTermCount(String question) {
        return CorpusLexicalIndex.questionTermCount(question);
    }

    /**
     * {@code matchedTerms} is the number of distinct question terms the ADR contains (Story 0275 D1);
     * {@link #UNKNOWN_MATCHED_TERMS} when not reported.
     */
    public record Hit(String path, String adrNumber, int relevance, int matchedTerms) {
        public static final int UNKNOWN_MATCHED_TERMS = -1;

        public Hit(String path, String adrNumber, int relevance) {
            this(path, adrNumber, relevance, UNKNOWN_MATCHED_TERMS);
        }
    }

    /** {@code questionTerms} is 0 when not reported, which disables the Story 0275 coverage filter. */
    public record SearchResult(
            List<Hit> hits,
            boolean complete,
            String omissionReason,
            boolean indexBuilt,
            int indexedDocumentCount,
            int questionTerms,
            List<String> warnings
    ) {
        public SearchResult {
            hits = List.copyOf(hits);
            warnings = List.copyOf(warnings);
        }

        public SearchResult(List<Hit> hits, boolean complete, String omissionReason,
                            boolean indexBuilt, int indexedDocumentCount, int questionTerms) {
            this(hits, complete, omissionReason, indexBuilt, indexedDocumentCount, questionTerms, List.of());
        }

        public SearchResult(List<Hit> hits, boolean complete, String omissionReason,
                            boolean indexBuilt, int indexedDocumentCount) {
            this(hits, complete, omissionReason, indexBuilt, indexedDocumentCount, 0);
        }
    }
}
