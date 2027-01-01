package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunk;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class RepositoryDocumentInventory {

    private static final long MAX_TOTAL_BYTES = 8L * 1024 * 1024;
    private static final long MAX_ELAPSED_NANOS = Duration.ofSeconds(60).toNanos();

    private final SourceRepository sources;
    private final DocumentGitObjectReader gitReader;
    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    public Inventory inventory(DocumentCorpus corpus, UUID projectId, UUID repositoryId, String revision) {
        long started = System.nanoTime();
        requireEligibleSource(projectId, repositoryId);
        DocumentGitObjectReader.Commit commit = gitReader.resolve(repositoryId, revision, remaining(started));
        DocumentRoots roots = documentRoots.rootsFor(repositoryId);
        String root = roots.root(corpus);
        List<DocumentGitObjectReader.TreeEntry> entries =
                gitReader.listEntries(commit, corpus, root, roots.configured(corpus), remaining(started));

        List<DocumentFile> documents = new java.util.ArrayList<>(entries.size());
        java.util.Map<UUID, List<DocumentChunk>> chunks = new java.util.LinkedHashMap<>();
        long totalBytes = 0;
        for (DocumentGitObjectReader.TreeEntry entry : entries) {
            byte[] contentBytes = gitReader.readBlob(commit, corpus, entry, remaining(started));
            totalBytes += contentBytes.length;
            if (totalBytes > MAX_TOTAL_BYTES) {
                throw new IllegalStateException(corpus.reasonPrefix() + " inventory byte limit exceeded");
            }
            String content = decode(contentBytes, entry.path());
            String number = corpus.documentNumber(root, entry.path()).orElseThrow(
                    () -> new IllegalStateException(corpus.reasonPrefix() + " Git entry name is invalid"));
            UUID sourceId = canonicalSourceId(projectId, repositoryId, entry.path());
            documents.add(new DocumentFile(entry.path(), number, sha256(content), sourceId));
            // Story 0269: the plan is computed from content already read; no extra I/O.
            chunks.put(sourceId, corpus.chunk(number, content));
        }

        String digestInput = documents.stream()
                .map(document -> document.path() + "\n" + document.contentHash())
                .reduce("", (left, right) -> left + right + "\n");
        return new Inventory(commit, List.copyOf(documents), sha256(digestInput), totalBytes, chunks,
                CorpusDigestService.digestOf(entries));
    }

    public DocumentFileContent readDocument(DocumentCorpus corpus, UUID projectId, UUID repositoryId,
            String revision, DocumentFile file) {
        DocumentRoots roots = documentRoots.rootsFor(repositoryId);
        String root = roots.root(corpus);
        if (file == null
                || file.path() == null
                || !corpus.documentNumber(root, file.path()).equals(java.util.Optional.ofNullable(file.number()))
                || file.number() == null
                || file.contentHash() == null
                || !file.contentHash().matches("[0-9a-f]{64}")
                || !canonicalSourceId(projectId, repositoryId, file.path()).equals(file.sourceId())) {
            throw new IllegalStateException(corpus.reasonPrefix() + " queue identity is invalid");
        }
        requireEligibleSource(projectId, repositoryId);
        long started = System.nanoTime();
        DocumentGitObjectReader.Commit commit = gitReader.resolve(repositoryId, revision, remaining(started));
        DocumentGitObjectReader.TreeEntry entry = gitReader
                .listEntries(commit, corpus, root, roots.configured(corpus), remaining(started)).stream()
                .filter(candidate -> candidate.path().equals(file.path()))
                .findFirst()
                .orElseThrow(() -> new IllegalStateException(
                        corpus.reasonPrefix() + " document is absent from the pinned commit"));
        String content = decode(gitReader.readBlob(commit, corpus, entry, remaining(started)), file.path());
        if (!sha256(content).equals(file.contentHash())) {
            throw new IllegalStateException(
                    corpus.reasonPrefix() + " document changed or could not be read at its pinned revision");
        }
        return new DocumentFileContent(file, content);
    }

    private void requireEligibleSource(UUID projectId, UUID repositoryId) {
        sources.findByIdAndProject_IdAndActiveTrue(repositoryId, projectId)
                .filter(value -> value.getType() == SourceType.GIT_REPOSITORY)
                .orElseThrow(() -> new IllegalStateException("Document repository source is unavailable"));
    }

    private static Duration remaining(long started) {
        long left = MAX_ELAPSED_NANOS - (System.nanoTime() - started);
        if (left <= 0) throw new IllegalStateException("Document inventory deadline exceeded");
        return Duration.ofNanos(left);
    }

    private static String decode(byte[] bytes, String path) {
        try {
            return StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
                    .onUnmappableCharacter(java.nio.charset.CodingErrorAction.REPORT)
                    .decode(java.nio.ByteBuffer.wrap(bytes)).toString();
        } catch (java.nio.charset.CharacterCodingException failure) {
            throw new IllegalStateException("Document is not valid UTF-8: " + path, failure);
        }
    }

    public static UUID canonicalSourceId(UUID projectId, UUID repositoryId, String path) {
        String identity = projectId + ":" + repositoryId + ":" + path;
        return UUID.nameUUIDFromBytes(identity.getBytes(StandardCharsets.UTF_8));
    }

    private static String sha256(String value) {
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 is unavailable", impossible);
        }
    }

    public record DocumentFile(String path, String number, String contentHash, UUID sourceId) {}
    public record DocumentFileContent(DocumentFile file, String content) {}
    public record Inventory(DocumentGitObjectReader.Commit commit, List<DocumentFile> documents,
            String digest, long totalBytes, java.util.Map<UUID, List<DocumentChunk>> chunksBySource,
            String corpusDigest) {
        public Inventory {
            documents = List.copyOf(documents);
            chunksBySource = java.util.Collections.unmodifiableMap(
                    new java.util.LinkedHashMap<>(chunksBySource == null ? java.util.Map.of() : chunksBySource));
        }

        public Inventory(DocumentGitObjectReader.Commit commit, List<DocumentFile> documents,
                String digest, long totalBytes, java.util.Map<UUID, List<DocumentChunk>> chunksBySource) {
            this(commit, documents, digest, totalBytes, chunksBySource, null);
        }

        public Inventory(DocumentGitObjectReader.Commit commit, List<DocumentFile> documents,
                String digest, long totalBytes) {
            this(commit, documents, digest, totalBytes, java.util.Map.of());
        }
    }
}
