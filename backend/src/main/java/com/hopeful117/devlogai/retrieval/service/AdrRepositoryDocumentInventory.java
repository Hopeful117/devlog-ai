package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.retrieval.chunking.AdrChunk;
import com.hopeful117.devlogai.retrieval.chunking.AdrMarkdownChunker;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
@RequiredArgsConstructor
public class AdrRepositoryDocumentInventory {

    private static final Pattern ADR_NAME = Pattern.compile("ADR-(\\d{3,})\\.md");
    private static final long MAX_TOTAL_BYTES = 8L * 1024 * 1024;
    private static final long MAX_ELAPSED_NANOS = Duration.ofSeconds(60).toNanos();

    private final SourceRepository sources;
    private final AdrGitObjectReader gitReader;

    public Inventory inventory(UUID projectId, UUID repositoryId, String revision) {
        long started = System.nanoTime();
        requireEligibleSource(projectId, repositoryId);
        AdrGitObjectReader.Commit commit = gitReader.resolve(repositoryId, revision, remaining(started));
        List<AdrGitObjectReader.TreeEntry> entries =
                gitReader.listAdrEntries(commit, remaining(started));

        List<AdrFile> documents = new java.util.ArrayList<>(entries.size());
        java.util.Map<UUID, List<AdrChunk>> chunks = new java.util.LinkedHashMap<>();
        long totalBytes = 0;
        for (AdrGitObjectReader.TreeEntry entry : entries) {
            byte[] contentBytes = gitReader.readBlob(commit, entry, remaining(started));
            totalBytes += contentBytes.length;
            if (totalBytes > MAX_TOTAL_BYTES) {
                throw new IllegalStateException("ADR inventory byte limit exceeded");
            }
            String content = decode(contentBytes, entry.path());
            Matcher matcher = ADR_NAME.matcher(entry.path().substring(entry.path().lastIndexOf('/') + 1));
            if (!matcher.matches()) {
                throw new IllegalStateException("ADR Git entry name is invalid");
            }
            UUID sourceId = canonicalSourceId(projectId, repositoryId, entry.path());
            documents.add(new AdrFile(entry.path(), matcher.group(1), sha256(content), sourceId));
            // Story 0269: the plan is computed from content already read; no extra I/O.
            chunks.put(sourceId, AdrMarkdownChunker.chunk(matcher.group(1), content));
        }

        String digestInput = documents.stream()
                .map(document -> document.path() + "\n" + document.contentHash())
                .reduce("", (left, right) -> left + right + "\n");
        return new Inventory(commit, List.copyOf(documents), sha256(digestInput), totalBytes, chunks);
    }

    public AdrFileContent readDocument(UUID projectId, UUID repositoryId,
            String revision, AdrFile file) {
        if (file == null
                || file.path() == null
                || !file.path().matches("docs/decisions/ADR-\\d{3,}\\.md")
                || file.adrNumber() == null
                || !file.path().endsWith("ADR-" + file.adrNumber() + ".md")
                || file.contentHash() == null
                || !file.contentHash().matches("[0-9a-f]{64}")
                || !canonicalSourceId(projectId, repositoryId, file.path()).equals(file.sourceId())) {
            throw new IllegalStateException("ADR queue identity is invalid");
        }
        requireEligibleSource(projectId, repositoryId);
        long started = System.nanoTime();
        AdrGitObjectReader.Commit commit = gitReader.resolve(repositoryId, revision, remaining(started));
        AdrGitObjectReader.TreeEntry entry = gitReader.listAdrEntries(commit, remaining(started)).stream()
                .filter(candidate -> candidate.path().equals(file.path()))
                .findFirst()
                .orElseThrow(() -> new IllegalStateException(
                        "ADR document is absent from the pinned commit"));
        String content = decode(gitReader.readBlob(commit, entry, remaining(started)), file.path());
        if (!sha256(content).equals(file.contentHash())) {
            throw new IllegalStateException(
                    "ADR document changed or could not be read at its pinned revision");
        }
        return new AdrFileContent(file, content);
    }

    private void requireEligibleSource(UUID projectId, UUID repositoryId) {
        sources.findByIdAndProject_IdAndActiveTrue(repositoryId, projectId)
                .filter(value -> value.getType() == SourceType.GIT_REPOSITORY)
                .orElseThrow(() -> new IllegalStateException("ADR repository source is unavailable"));
    }

    private static Duration remaining(long started) {
        long left = MAX_ELAPSED_NANOS - (System.nanoTime() - started);
        if (left <= 0) throw new IllegalStateException("ADR inventory deadline exceeded");
        return Duration.ofNanos(left);
    }

    private static String decode(byte[] bytes, String path) {
        try {
            return StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
                    .onUnmappableCharacter(java.nio.charset.CodingErrorAction.REPORT)
                    .decode(java.nio.ByteBuffer.wrap(bytes)).toString();
        } catch (java.nio.charset.CharacterCodingException failure) {
            throw new IllegalStateException("ADR document is not valid UTF-8: " + path, failure);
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

    public record AdrFile(String path, String adrNumber, String contentHash, UUID sourceId) {}
    public record AdrFileContent(AdrFile file, String content) {}
    public record Inventory(AdrGitObjectReader.Commit commit, List<AdrFile> documents,
            String digest, long totalBytes, java.util.Map<UUID, List<AdrChunk>> chunksBySource) {
        public Inventory {
            documents = List.copyOf(documents);
            chunksBySource = java.util.Collections.unmodifiableMap(
                    new java.util.LinkedHashMap<>(chunksBySource == null ? java.util.Map.of() : chunksBySource));
        }

        public Inventory(AdrGitObjectReader.Commit commit, List<AdrFile> documents,
                String digest, long totalBytes) {
            this(commit, documents, digest, totalBytes, java.util.Map.of());
        }
    }
}
