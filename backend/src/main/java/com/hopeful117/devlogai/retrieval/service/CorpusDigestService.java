package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * Tells whether an index generation covers the corpus content of another revision
 * (Story 0312, ADR-080 D18). The digest reads the Git tree only, never a document. It is a
 * pure function of a source, a corpus and a commit, so successful results are cached.
 */
@Service
public class CorpusDigestService {

    public enum Match { IDENTICAL, DIFFERENT, UNAVAILABLE }

    private static final Logger log = LoggerFactory.getLogger(CorpusDigestService.class);
    private static final Duration TIMEOUT = Duration.ofSeconds(5);
    private static final int CACHE_LIMIT = 64;

    private final DocumentGitObjectReader gitReader;
    private final Map<Key, String> cache = new LinkedHashMap<>(16, 0.75f, true) {
        @Override
        protected boolean removeEldestEntry(Map.Entry<Key, String> eldest) {
            return size() > CACHE_LIMIT;
        }
    };

    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    public CorpusDigestService(DocumentGitObjectReader gitReader) {
        this.gitReader = gitReader;
    }

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    /** Never throws: anything that prevents the comparison is {@link Match#UNAVAILABLE}. */
    public Match compare(RetrievalCorpusGeneration generation, String revision) {
        if (revision == null || generation.getTargetRevision() == null) return Match.UNAVAILABLE;
        UUID sourceId = generation.getSourceRepositoryId();
        // Story 0329: a generation built for one root never serves another, even at the same commit.
        if (!generation.builtFor(generation.getCorpus(), documentRoots.rootsFor(sourceId))) return Match.DIFFERENT;
        if (revision.equalsIgnoreCase(generation.getTargetRevision())) return Match.IDENTICAL;
        Optional<String> indexed = generation.getCorpusDigest() != null
                ? Optional.of(generation.getCorpusDigest())
                : digest(sourceId, generation.getCorpus(), generation.getTargetRevision());
        if (indexed.isEmpty()) return Match.UNAVAILABLE;
        return digest(sourceId, generation.getCorpus(), revision)
                .map(requested -> requested.equals(indexed.get()) ? Match.IDENTICAL : Match.DIFFERENT)
                .orElse(Match.UNAVAILABLE);
    }

    /** Digest of the corpus at an exact commit, or empty when it cannot be established safely. */
    public Optional<String> digest(UUID sourceId, DocumentCorpus corpus, String revision) {
        DocumentRoots roots = documentRoots.rootsFor(sourceId);
        String root = roots.root(corpus);
        Key key = new Key(sourceId, corpus, root, revision.toLowerCase(Locale.ROOT));
        synchronized (cache) {
            String known = cache.get(key);
            if (known != null) return Optional.of(known);
        }
        try {
            long deadline = System.nanoTime() + TIMEOUT.toNanos();
            var commit = gitReader.resolve(sourceId, revision, TIMEOUT);
            String digest = digestOf(gitReader.listEntries(
                    commit, corpus, root, roots.configured(corpus),
                    Duration.ofNanos(deadline - System.nanoTime())));
            synchronized (cache) {
                cache.put(key, digest);
            }
            return Optional.of(digest);
        } catch (RuntimeException failure) {
            log.warn("Corpus digest unavailable corpus={} source={} revision={}: {}",
                    corpus, sourceId, revision, failure.getMessage());
            return Optional.empty();
        }
    }

    /** SHA-256 of the ordered eligible paths and their Git object identifiers. */
    static String digestOf(List<DocumentGitObjectReader.TreeEntry> entries) {
        StringBuilder input = new StringBuilder();
        entries.stream().sorted(Comparator.comparing(DocumentGitObjectReader.TreeEntry::path))
                .forEach(entry -> input.append(entry.path()).append('\0').append(entry.objectId()).append('\n'));
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(input.toString().getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 is unavailable", impossible);
        }
    }

    private record Key(UUID sourceId, DocumentCorpus corpus, String root, String revision) {}
}
