package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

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
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Reconstructible, bounded lexical inventory of one {@link DocumentCorpus} for question-driven
 * discovery. Extracted unchanged from the ADR index (Story 0260) by Story 0311.
 *
 * <p>The index is only a locator. Candidate bodies are always re-read from the
 * pinned workspace by {@link SecureRepositoryContentReader} before becoming
 * evidence.</p>
 */
final class CorpusLexicalIndex {
    private static final Logger log = LoggerFactory.getLogger(CorpusLexicalIndex.class);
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

    private static final int MAX_DOCUMENTS = 512;
    private static final long MAX_INDEX_UTF8_BYTES = 8L * 1024 * 1024;
    private static final int MAX_INDEXED_TERM_OCCURRENCES = 1_000_000;
    private static final int MAX_UNIQUE_TERMS = 100_000;
    private static final long MAX_BUILD_NANOS = 60_000_000_000L;
    private static final int MAX_CACHED_REVISIONS = 2;
    private static final int MAX_DUPLICATE_WARNINGS = 20;

    private final DocumentCorpus corpus;
    private final SecureRepositoryContentReader contentReader;
    private final LinkedHashMap<IndexKey, TermIndex> cache =
            new LinkedHashMap<>(4, 0.75f, true);

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    CorpusLexicalIndex(DocumentCorpus corpus, SecureRepositoryContentReader contentReader) {
        this.corpus = corpus;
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

        DocumentRoots roots = documentRoots.rootsFor(scope.sourceId());
        String configuredRoot = roots.root(corpus);
        IndexKey key = new IndexKey(scope.projectId(), scope.sourceId(), configuredRoot, scope.resolvedRevision());
        TermIndex index = cache.get(key);
        boolean built = false;
        if (index == null) {
            BuildResult build = build(workspace, configuredRoot, roots.configured(corpus));
            if (build.index() == null) {
                log.warn("{} discovery index omitted for project/source/revision {} / {} / {}: {}",
                        corpus, key.projectId(), key.sourceId(), key.revision(), build.reason());
                return SearchResult.omitted(build.reason(), false);
            }
            index = build.index();
            cache.put(key, index);
            evictIfNeeded();
            built = true;
        }
        return new SearchResult(index.search(question), true, null, built, index.documents().size(),
                questionTermCount(question), index.termWeights(question), index.warnings());
    }

    private BuildResult build(SynchronizedWorkspace workspace, String configuredRoot, boolean required) {
        long started = System.nanoTime();
        Path root;
        Path corpusRoot;
        List<Path> paths = new ArrayList<>();
        List<String> warnings;
        try {
            root = workspace.path().toAbsolutePath().normalize().toRealPath();
            corpusRoot = root.resolve(configuredRoot).normalize();
            if (!corpusRoot.startsWith(root) || containsSymbolicLink(root, corpusRoot)) {
                return omitted("UNSAFE_%s_INVENTORY_PATH");
            }
            if (!Files.exists(corpusRoot, LinkOption.NOFOLLOW_LINKS)) {
                // Story 0329: a configured root that is absent is never a silent empty corpus.
                return required ? omitted("%s_ROOT_NOT_FOUND") : BuildResult.complete(TermIndex.empty());
            }
            if (!Files.isDirectory(corpusRoot, LinkOption.NOFOLLOW_LINKS)
                    || !corpusRoot.toRealPath().startsWith(root)) {
                return omitted("UNSAFE_%s_INVENTORY_PATH");
            }
            try (DirectoryStream<Path> entries = Files.newDirectoryStream(corpusRoot)) {
                for (Path entry : entries) {
                    Path document = documentIn(root, configuredRoot, entry);
                    if (document != null) {
                        if (paths.size() == MAX_DOCUMENTS) return omitted("%s_DOCUMENT_COUNT_LIMIT");
                        paths.add(document);
                    }
                    if (elapsed(started)) return omitted("%s_INDEX_BUILD_TIMEOUT");
                }
            }
            warnings = leaveOutDuplicatedAdrs(root, configuredRoot, paths);
        } catch (IOException | SecurityException exception) {
            return omitted("%s_INVENTORY_UNAVAILABLE");
        }

        paths.sort(Comparator.comparing(path -> relative(root, path)));
        Map<String, Map<String, Integer>> postings = new HashMap<>();
        Map<String, DocumentDescriptor> documents = new HashMap<>();
        long totalUtf8Bytes = 0;
        int totalTermOccurrences = 0;
        for (Path path : paths) {
            if (elapsed(started)) return omitted("%s_INDEX_BUILD_TIMEOUT");
            if (containsSymbolicLink(root, path)
                    || !Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
                return omitted("%s_DOCUMENT_UNSAFE_PATH");
            }
            long fileSize;
            try {
                fileSize = Files.size(path);
            } catch (IOException | SecurityException exception) {
                return omitted("%s_DOCUMENT_UNAVAILABLE");
            }
            if (totalUtf8Bytes + fileSize > MAX_INDEX_UTF8_BYTES) {
                return omitted("%s_INDEX_BYTE_LIMIT");
            }
            String relativePath = relative(root, path);
            SecureRepositoryContentReader.ReadResult read =
                    contentReader.readComplete(workspace, relativePath, Integer.MAX_VALUE);
            if (read.status() != SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                    || read.text() == null) {
                return omitted(read.reason() == null
                        ? "%s_DOCUMENT_UNAVAILABLE" : "%s_" + read.reason());
            }
            byte[] bytes = read.text().getBytes(StandardCharsets.UTF_8);
            totalUtf8Bytes += bytes.length;
            if (totalUtf8Bytes > MAX_INDEX_UTF8_BYTES) {
                return omitted("%s_INDEX_BYTE_LIMIT");
            }
            Map<String, Integer> termFrequencies = termFrequencies(read.text());
            totalTermOccurrences += termFrequencies.values().stream().mapToInt(Integer::intValue).sum();
            if (totalTermOccurrences > MAX_INDEXED_TERM_OCCURRENCES) {
                return omitted("%s_INDEX_TERM_LIMIT");
            }
            if (postings.size() + termFrequencies.keySet().stream()
                    .filter(term -> !postings.containsKey(term)).count() > MAX_UNIQUE_TERMS) {
                return omitted("%s_INDEX_VOCABULARY_LIMIT");
            }
            DocumentDescriptor descriptor = new DocumentDescriptor(relativePath,
                    corpus.documentNumber(configuredRoot, relativePath).orElseThrow(),
                    termFrequencies.values().stream().mapToInt(Integer::intValue).sum());
            documents.put(relativePath, descriptor);
            termFrequencies.forEach((term, frequency) ->
                    postings.computeIfAbsent(term, ignored -> new HashMap<>())
                            .put(relativePath, frequency));
        }
        if (elapsed(started)) return omitted("%s_INDEX_BUILD_TIMEOUT");
        return BuildResult.complete(new TermIndex(
                Map.copyOf(documents),
                immutablePostings(postings),
                totalUtf8Bytes,
                warnings));
    }

    /** The corpus document that a direct child of the corpus root is or holds, or {@code null}. */
    private Path documentIn(Path root, String configuredRoot, Path entry) {
        if (corpus.documentNumber(configuredRoot, relative(root, entry)).isPresent()) return entry;
        if (corpus != DocumentCorpus.ENGINEERING_STORY) return null;
        Path story = entry.resolve("story.md");
        return corpus.documentNumber(configuredRoot, relative(root, story)).isPresent()
                && Files.exists(story, LinkOption.NOFOLLOW_LINKS) ? story : null;
    }

    /** Story 0329 D3: several ADR files with one number are all left out, and said so. */
    private List<String> leaveOutDuplicatedAdrs(Path root, String configuredRoot, List<Path> paths) {
        if (corpus != DocumentCorpus.ADR) return List.of();
        Map<String, List<Path>> byNumber = new TreeMap<>();
        paths.forEach(path -> byNumber.computeIfAbsent(
                corpus.documentNumber(configuredRoot, relative(root, path)).orElseThrow(),
                ignored -> new ArrayList<>()).add(path));
        List<String> warnings = new ArrayList<>();
        byNumber.forEach((number, files) -> {
            if (files.size() > 1) {
                paths.removeAll(files);
                if (warnings.size() < MAX_DUPLICATE_WARNINGS) {
                    warnings.add(corpus.reasonPrefix() + "_DUPLICATE_NUMBER:" + number);
                }
            }
        });
        return List.copyOf(warnings);
    }

    private static String relative(Path root, Path path) {
        return root.relativize(path).toString().replace('\\', '/');
    }

    private BuildResult omitted(String reason) {
        return BuildResult.omitted(reason.replace("%s", corpus.reasonPrefix()));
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

    static Map<String, Integer> termFrequencies(String text) {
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

    private record IndexKey(java.util.UUID projectId, java.util.UUID sourceId, String root, String revision) { }

    private record DocumentDescriptor(String path, String number, int termCount) { }

    private record TermIndex(
            Map<String, DocumentDescriptor> documents,
            Map<String, Map<String, Integer>> postings,
            long utf8Bytes,
            List<String> warnings
    ) {
        private static TermIndex empty() {
            return new TermIndex(Map.of(), Map.of(), 0, List.of());
        }

        private double inverseFrequency(int documentFrequency) {
            return Math.log1p((documents.size() - documentFrequency + 0.5) / (documentFrequency + 0.5));
        }

        /** Question terms found in the corpus, with the weight used for scoring. */
        private Map<String, Double> termWeights(String question) {
            Map<String, Double> weights = new LinkedHashMap<>();
            for (String term : termFrequencies(question).keySet().stream().sorted().toList()) {
                Map<String, Integer> termPostings = postings.get(term);
                if (termPostings != null) weights.put(term, inverseFrequency(termPostings.size()));
            }
            return weights;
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
                double inverseFrequency = inverseFrequency(termPostings.size());
                termPostings.forEach((path, frequency) -> {
                    DocumentDescriptor descriptor = documents.get(path);
                    double termFrequencyWeight = 1.0 + Math.log(frequency);
                    double lengthNormalization = 1.0 / Math.sqrt(Math.max(1, descriptor.termCount()));
                    scores.merge(path, inverseFrequency * termFrequencyWeight * lengthNormalization,
                            Double::sum);
                    matchedTerms.merge(path, 1, Integer::sum);
                });
            }
            return scores.entrySet().stream()
                    .map(entry -> {
                        DocumentDescriptor descriptor = documents.get(entry.getKey());
                        return new Hit(descriptor.path(), descriptor.number(),
                                (int) Math.max(1, Math.round(entry.getValue() * 1000)),
                                matchedTerms.getOrDefault(entry.getKey(), 0));
                    })
                    .sorted(Comparator.comparingInt(Hit::relevance).reversed()
                            .thenComparing(Hit::path))
                    .toList();
        }
    }

    private record BuildResult(TermIndex index, String reason) {
        private static BuildResult complete(TermIndex index) {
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

    /** {@code matchedTerms} is the number of distinct question terms the document contains. */
    record Hit(String path, String number, int relevance, int matchedTerms) { }

    record SearchResult(
            List<Hit> hits,
            boolean complete,
            String omissionReason,
            boolean indexBuilt,
            int indexedDocumentCount,
            int questionTerms,
            Map<String, Double> termWeights,
            List<String> warnings
    ) {
        private static SearchResult omitted(String reason, boolean built) {
            return new SearchResult(List.of(), false, reason, built, 0, 0, Map.of(), List.of());
        }
    }
}
