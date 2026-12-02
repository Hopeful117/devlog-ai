package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Reconstructible, bounded lexical inventory for question-driven ADR discovery.
 *
 * <p>The index is only a locator. Candidate bodies are always re-read from the
 * pinned workspace by {@link SecureRepositoryContentReader} before becoming
 * evidence.</p>
 */
@Component
public class AdrDocumentDiscoveryIndex {
    private static final Logger log = LoggerFactory.getLogger(AdrDocumentDiscoveryIndex.class);
    private static final Pattern ADR_FILENAME = Pattern.compile("ADR-(\\d{3,})\\.md");
    private static final Pattern WORD = Pattern.compile("[\\p{L}\\p{N}]{2,}");
    private static final Set<String> STOP_WORDS = Set.of(
            "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
            "can", "could", "did", "do", "does", "for", "from", "has", "have", "how",
            "in", "into", "is", "it", "its", "may", "might", "of", "on", "or", "our",
            "should", "that", "the", "their", "them", "there", "these", "this", "those",
            "to", "was", "we", "were", "what", "when", "where", "which", "who", "why",
            "will", "with", "would", "you", "your",
            "au", "aux", "avec", "ce", "ces", "dans", "de", "des", "du", "elle", "en",
            "est", "et", "il", "la", "le", "les", "leur", "ou", "par", "pour", "que",
            "qui", "sur", "un", "une");

    private static final int MAX_ADR_DOCUMENTS = 512;
    private static final long MAX_INDEX_UTF8_BYTES = 8L * 1024 * 1024;
    private static final int MAX_INDEXED_TERM_OCCURRENCES = 1_000_000;
    private static final int MAX_UNIQUE_TERMS = 100_000;
    private static final long MAX_BUILD_NANOS = 60_000_000_000L;
    private static final int MAX_CACHED_REVISIONS = 2;

    private final SecureRepositoryContentReader contentReader;
    private final LinkedHashMap<IndexKey, AdrIndex> cache =
            new LinkedHashMap<>(4, 0.75f, true);

    public AdrDocumentDiscoveryIndex(SecureRepositoryContentReader contentReader) {
        this.contentReader = contentReader;
    }

    /**
     * Searches the exact project/source/revision inventory. Calls are
     * synchronized to prevent duplicate cache-miss builds and partial entries.
     */
    public synchronized SearchResult search(
            RepositoryRevisionScope scope,
            SynchronizedWorkspace workspace,
            String question
    ) {
        if (scope == null || workspace == null || question == null || question.isBlank()) {
            return SearchResult.omitted("QUESTION_OR_REVISION_SCOPE_UNAVAILABLE", false);
        }
        if (!scope.sourceId().equals(workspace.sourceId())
                || !scope.resolvedRevision().equalsIgnoreCase(workspace.resolvedRevision())
                || (scope.workspacePath() != null
                && !scope.workspacePath().toAbsolutePath().normalize()
                .equals(workspace.path().toAbsolutePath().normalize()))) {
            return SearchResult.omitted("PINNED_SCOPE_MISMATCH", false);
        }

        IndexKey key = new IndexKey(scope.projectId(), scope.sourceId(), scope.resolvedRevision());
        AdrIndex index = cache.get(key);
        boolean built = false;
        if (index == null) {
            BuildResult build = build(scope, workspace);
            if (build.index() == null) {
                log.warn("ADR discovery index omitted for project/source/revision {} / {} / {}: {}",
                        key.projectId(), key.sourceId(), key.revision(), build.reason());
                return SearchResult.omitted(build.reason(), false);
            }
            index = build.index();
            cache.put(key, index);
            evictIfNeeded();
            built = true;
        }
        return new SearchResult(index.search(question), true, null, built, index.documents().size(),
                questionTermCount(question));
    }

    private BuildResult build(RepositoryRevisionScope scope, SynchronizedWorkspace workspace) {
        long started = System.nanoTime();
        Path root;
        Path decisions;
        List<Path> adrPaths = new ArrayList<>();
        try {
            root = workspace.path().toAbsolutePath().normalize().toRealPath();
            decisions = root.resolve("docs/decisions").normalize();
            if (!decisions.startsWith(root) || containsSymbolicLink(root, decisions)) {
                return BuildResult.omitted("UNSAFE_ADR_INVENTORY_PATH");
            }
            if (!Files.exists(decisions, LinkOption.NOFOLLOW_LINKS)) {
                return BuildResult.complete(AdrIndex.empty());
            }
            if (!Files.isDirectory(decisions, LinkOption.NOFOLLOW_LINKS)
                    || !decisions.toRealPath().startsWith(root)) {
                return BuildResult.omitted("UNSAFE_ADR_INVENTORY_PATH");
            }
            try (DirectoryStream<Path> entries = Files.newDirectoryStream(decisions)) {
                for (Path entry : entries) {
                    if (ADR_FILENAME.matcher(entry.getFileName().toString()).matches()) {
                        if (adrPaths.size() == MAX_ADR_DOCUMENTS) {
                            return BuildResult.omitted("ADR_DOCUMENT_COUNT_LIMIT");
                        }
                        adrPaths.add(entry);
                    }
                    if (elapsed(started)) return BuildResult.omitted("ADR_INDEX_BUILD_TIMEOUT");
                }
            }
        } catch (IOException | SecurityException exception) {
            return BuildResult.omitted("ADR_INVENTORY_UNAVAILABLE");
        }

        adrPaths.sort(Comparator.comparing(path -> path.getFileName().toString()));
        Map<String, Map<String, Integer>> postings = new HashMap<>();
        Map<String, AdrDescriptor> documents = new HashMap<>();
        long totalUtf8Bytes = 0;
        int totalTermOccurrences = 0;
        for (Path path : adrPaths) {
            if (elapsed(started)) return BuildResult.omitted("ADR_INDEX_BUILD_TIMEOUT");
            if (Files.isSymbolicLink(path)
                    || !Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
                return BuildResult.omitted("ADR_DOCUMENT_UNSAFE_PATH");
            }
            long fileSize;
            try {
                fileSize = Files.size(path);
            } catch (IOException | SecurityException exception) {
                return BuildResult.omitted("ADR_DOCUMENT_UNAVAILABLE");
            }
            if (totalUtf8Bytes + fileSize > MAX_INDEX_UTF8_BYTES) {
                return BuildResult.omitted("ADR_INDEX_BYTE_LIMIT");
            }
            String relativePath = root.relativize(path).toString().replace('\\', '/');
            SecureRepositoryContentReader.ReadResult read =
                    contentReader.readComplete(workspace, relativePath, Integer.MAX_VALUE);
            if (read.status() != SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                    || read.text() == null) {
                return BuildResult.omitted(read.reason() == null
                        ? "ADR_DOCUMENT_UNAVAILABLE" : "ADR_" + read.reason());
            }
            byte[] bytes = read.text().getBytes(StandardCharsets.UTF_8);
            totalUtf8Bytes += bytes.length;
            if (totalUtf8Bytes > MAX_INDEX_UTF8_BYTES) {
                return BuildResult.omitted("ADR_INDEX_BYTE_LIMIT");
            }
            Map<String, Integer> termFrequencies = termFrequencies(read.text());
            totalTermOccurrences += termFrequencies.values().stream().mapToInt(Integer::intValue).sum();
            if (totalTermOccurrences > MAX_INDEXED_TERM_OCCURRENCES) {
                return BuildResult.omitted("ADR_INDEX_TERM_LIMIT");
            }
            if (postings.size() + termFrequencies.keySet().stream()
                    .filter(term -> !postings.containsKey(term)).count() > MAX_UNIQUE_TERMS) {
                return BuildResult.omitted("ADR_INDEX_VOCABULARY_LIMIT");
            }
            Matcher filename = ADR_FILENAME.matcher(path.getFileName().toString());
            if (!filename.matches()) continue;
            AdrDescriptor descriptor = new AdrDescriptor(relativePath, filename.group(1),
                    termFrequencies.values().stream().mapToInt(Integer::intValue).sum());
            documents.put(relativePath, descriptor);
            termFrequencies.forEach((term, frequency) ->
                    postings.computeIfAbsent(term, ignored -> new HashMap<>())
                            .put(relativePath, frequency));
        }
        if (elapsed(started)) return BuildResult.omitted("ADR_INDEX_BUILD_TIMEOUT");
        return BuildResult.complete(new AdrIndex(
                Map.copyOf(documents),
                immutablePostings(postings),
                totalUtf8Bytes));
    }

    private boolean containsSymbolicLink(Path root, Path candidate) {
        Path current = root;
        for (Path segment : root.relativize(candidate)) {
            current = current.resolve(segment);
            if (Files.isSymbolicLink(current)) return true;
        }
        return false;
    }

    private Map<String, Map<String, Integer>> immutablePostings(
            Map<String, Map<String, Integer>> postings
    ) {
        Map<String, Map<String, Integer>> immutable = new HashMap<>();
        postings.forEach((term, values) -> immutable.put(term, Map.copyOf(values)));
        return Map.copyOf(immutable);
    }

    private static Map<String, Integer> termFrequencies(String text) {
        Map<String, Integer> frequencies = new HashMap<>();
        Matcher matcher = WORD.matcher(
                Normalizer.normalize(text, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT));
        while (matcher.find()) {
            String term = matcher.group();
            if (!STOP_WORDS.contains(term)) frequencies.merge(term, 1, Integer::sum);
        }
        return frequencies;
    }

    private boolean elapsed(long started) {
        return System.nanoTime() - started > MAX_BUILD_NANOS;
    }

    private void evictIfNeeded() {
        while (cache.size() > MAX_CACHED_REVISIONS) {
            IndexKey eldest = cache.keySet().iterator().next();
            cache.remove(eldest);
        }
    }

    private record IndexKey(java.util.UUID projectId, java.util.UUID sourceId, String revision) { }

    private record AdrDescriptor(String path, String number, int termCount) { }

    private record AdrIndex(
            Map<String, AdrDescriptor> documents,
            Map<String, Map<String, Integer>> postings,
            long utf8Bytes
    ) {
        private static AdrIndex empty() {
            return new AdrIndex(Map.of(), Map.of(), 0);
        }

        private List<Hit> search(String question) {
            Set<String> queryTerms = new LinkedHashSet<>();
            queryTerms.addAll(termFrequencies(
                    Normalizer.normalize(question, Normalizer.Form.NFKC)).keySet());
            if (queryTerms.isEmpty() || documents.isEmpty()) return List.of();

            Map<String, Double> scores = new HashMap<>();
            Map<String, Integer> matchedTerms = new HashMap<>();  // Story 0275 D1
            for (String term : queryTerms) {
                Map<String, Integer> termPostings = postings.get(term);
                if (termPostings == null) continue;
                int documentFrequency = termPostings.size();
                double inverseFrequency = Math.log1p(
                        (documents.size() - documentFrequency + 0.5) / (documentFrequency + 0.5));
                termPostings.forEach((path, frequency) -> {
                    AdrDescriptor descriptor = documents.get(path);
                    double termFrequencyWeight = 1.0 + Math.log(frequency);
                    double lengthNormalization = 1.0 / Math.sqrt(Math.max(1, descriptor.termCount()));
                    scores.merge(path, inverseFrequency * termFrequencyWeight * lengthNormalization,
                            Double::sum);
                    matchedTerms.merge(path, 1, Integer::sum);
                });
            }
            return scores.entrySet().stream()
                    .map(entry -> {
                        AdrDescriptor descriptor = documents.get(entry.getKey());
                        return new Hit(descriptor.path(), descriptor.number(),
                                (int) Math.max(1, Math.round(entry.getValue() * 1000)),
                                matchedTerms.getOrDefault(entry.getKey(), 0));
                    })
                    .sorted(Comparator.comparingInt(Hit::relevance).reversed()
                            .thenComparing(Hit::path))
                    .toList();
        }
    }

    private record BuildResult(AdrIndex index, String reason) {
        private static BuildResult complete(AdrIndex index) {
            return new BuildResult(index, null);
        }

        private static BuildResult omitted(String reason) {
            return new BuildResult(null, reason);
        }
    }

    /** Distinct non-stop-word question terms, as used for scoring (Story 0275 D1). */
    static int questionTermCount(String question) {
        return termFrequencies(Normalizer.normalize(question, Normalizer.Form.NFKC)).size();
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
            int questionTerms
    ) {
        public SearchResult {
            hits = List.copyOf(hits);
        }

        public SearchResult(List<Hit> hits, boolean complete, String omissionReason,
                            boolean indexBuilt, int indexedDocumentCount) {
            this(hits, complete, omissionReason, indexBuilt, indexedDocumentCount, 0);
        }

        private static SearchResult omitted(String reason, boolean built) {
            return new SearchResult(List.of(), false, reason, built, 0, 0);
        }
    }
}
