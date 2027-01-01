package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

/**
 * Question-driven discovery of numbered Engineering Story documents (Story 0311, ADR-080 D15).
 * Same scoring, limits and safety checks as the ADR index; a locator, never evidence.
 */
@Component
public class StoryDocumentDiscoveryIndex {
    private final CorpusLexicalIndex index;

    public StoryDocumentDiscoveryIndex(SecureRepositoryContentReader contentReader) {
        this.index = new CorpusLexicalIndex(DocumentCorpus.ENGINEERING_STORY, contentReader);
    }

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        index.setDocumentRoots(documentRoots);
    }

    public SearchResult search(RepositoryRevisionScope scope, SynchronizedWorkspace workspace, String question) {
        CorpusLexicalIndex.SearchResult result = index.search(scope, workspace, question);
        return new SearchResult(result.hits().stream()
                .map(hit -> new Hit(hit.path(), hit.number(), hit.relevance(), hit.matchedTerms()))
                .toList(), result.complete(), result.omissionReason(), result.indexBuilt(),
                result.questionTerms(), result.termWeights());
    }

    /** Term frequencies of a passage, tokenized exactly like the index. */
    public static Map<String, Integer> termFrequencies(String text) {
        return CorpusLexicalIndex.termFrequencies(text);
    }

    public record Hit(String path, String storyNumber, int relevance, int matchedTerms) { }

    /** {@code termWeights}: question terms present in the corpus, with their scoring weight. */
    public record SearchResult(List<Hit> hits, boolean complete, String omissionReason, boolean indexBuilt,
                               int questionTerms, Map<String, Double> termWeights) {
        public SearchResult {
            hits = List.copyOf(hits);
            termWeights = java.util.Collections.unmodifiableMap(new java.util.LinkedHashMap<>(termWeights));
        }
    }
}
