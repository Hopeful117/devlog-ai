package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
@RequiredArgsConstructor
public class AdrRepositoryDocumentInventory {

    private static final Pattern ADR_NAME = Pattern.compile("ADR-(\\d{3,})\\.md");
    private static final int MAX_DOCUMENTS = 512;
    private static final long MAX_TOTAL_BYTES = 8L * 1024 * 1024;
    private static final long MAX_ELAPSED_NANOS = Duration.ofSeconds(60).toNanos();

    private final SourceRepository sources;
    private final WorkspaceManager workspaceManager;
    private final SecureRepositoryContentReader contentReader;

    public Inventory inventory(UUID projectId, UUID repositoryId, String revision) {
        long started = System.nanoTime();
        Source source = sources.findByIdAndProject_IdAndActiveTrue(repositoryId, projectId)
                .filter(value -> value.getType() == SourceType.GIT_REPOSITORY)
                .orElseThrow(() -> new IllegalStateException("ADR repository source is unavailable"));
        SynchronizedWorkspace workspace = workspaceManager.synchronize(source, revision);
        if (!repositoryId.equals(workspace.sourceId())
                || !revision.equalsIgnoreCase(workspace.resolvedRevision())) {
            throw new IllegalStateException("ADR indexing workspace revision mismatch");
        }

        Path root;
        Path decisions;
        try {
            root = workspace.path().toAbsolutePath().normalize().toRealPath();
            decisions = root.resolve("docs/decisions").normalize();
            if (!decisions.startsWith(root) || containsSymlink(root, decisions)) {
                throw new IllegalStateException("Unsafe ADR inventory path");
            }
            if (!Files.exists(decisions, LinkOption.NOFOLLOW_LINKS)) {
                return new Inventory(workspace, List.of(), sha256(""), 0);
            }
            if (!Files.isDirectory(decisions, LinkOption.NOFOLLOW_LINKS)
                    || !decisions.toRealPath().startsWith(root)) {
                throw new IllegalStateException("Unsafe ADR decisions directory");
            }
        } catch (IOException | SecurityException failure) {
            throw new IllegalStateException("ADR inventory path is unavailable", failure);
        }

        List<Path> paths = new ArrayList<>();
        try (DirectoryStream<Path> entries = Files.newDirectoryStream(decisions)) {
            for (Path path : entries) {
                if (!ADR_NAME.matcher(path.getFileName().toString()).matches()) continue;
                if (paths.size() == MAX_DOCUMENTS) {
                    throw new IllegalStateException("ADR inventory document limit exceeded");
                }
                if (System.nanoTime() - started > MAX_ELAPSED_NANOS) {
                    throw new IllegalStateException("ADR inventory deadline exceeded");
                }
                paths.add(path);
            }
        } catch (IOException | SecurityException failure) {
            throw new IllegalStateException("ADR inventory enumeration failed", failure);
        }
        paths.sort(Comparator.comparing(path -> path.getFileName().toString()));

        List<AdrFile> documents = new ArrayList<>(paths.size());
        long totalBytes = 0;
        for (Path path : paths) {
            if (System.nanoTime() - started > MAX_ELAPSED_NANOS) {
                throw new IllegalStateException("ADR inventory deadline exceeded");
            }
            try {
                if (Files.isSymbolicLink(path)
                        || !Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
                    throw new IllegalStateException("ADR inventory contains an unsafe file");
                }
                totalBytes += Files.size(path);
            } catch (IOException | SecurityException failure) {
                throw new IllegalStateException("ADR document metadata is unavailable", failure);
            }
            if (totalBytes > MAX_TOTAL_BYTES) {
                throw new IllegalStateException("ADR inventory byte limit exceeded");
            }
            String relativePath = root.relativize(path).toString().replace('\\', '/');
            SecureRepositoryContentReader.ReadResult read =
                    contentReader.readComplete(workspace, relativePath, Integer.MAX_VALUE);
            if (read.status() != SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                    || read.text() == null) {
                throw new IllegalStateException("ADR document could not be read securely: " + relativePath);
            }
            Matcher matcher = ADR_NAME.matcher(path.getFileName().toString());
            if (!matcher.matches()) continue;
            documents.add(new AdrFile(relativePath, matcher.group(1),
                    sha256(read.text()), canonicalSourceId(projectId, repositoryId, relativePath)));
        }

        String digestInput = documents.stream()
                .map(document -> document.path() + "\n" + document.contentHash())
                .reduce("", (left, right) -> left + right + "\n");
        return new Inventory(workspace, List.copyOf(documents), sha256(digestInput), totalBytes);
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
        Source source = sources.findByIdAndProject_IdAndActiveTrue(repositoryId, projectId)
                .filter(value -> value.getType() == SourceType.GIT_REPOSITORY)
                .orElseThrow(() -> new IllegalStateException("ADR repository source is unavailable"));
        SynchronizedWorkspace workspace = workspaceManager.synchronize(source, revision);
        if (!repositoryId.equals(workspace.sourceId())
                || !revision.equalsIgnoreCase(workspace.resolvedRevision())) {
            throw new IllegalStateException("ADR document workspace revision mismatch");
        }
        SecureRepositoryContentReader.ReadResult read =
                contentReader.readComplete(workspace, file.path(), Integer.MAX_VALUE);
        if (read.status() != SecureRepositoryContentReader.ReadResult.Status.COMPLETE
                || read.text() == null || !sha256(read.text()).equals(file.contentHash())) {
            throw new IllegalStateException("ADR document changed or could not be read at its pinned revision");
        }
        return new AdrFileContent(file, read.text());
    }

    public static UUID canonicalSourceId(UUID projectId, UUID repositoryId, String path) {
        String identity = projectId + ":" + repositoryId + ":" + path;
        return UUID.nameUUIDFromBytes(identity.getBytes(StandardCharsets.UTF_8));
    }

    private static boolean containsSymlink(Path root, Path target) {
        Path current = root;
        for (Path segment : root.relativize(target)) {
            current = current.resolve(segment);
            if (Files.isSymbolicLink(current)) return true;
        }
        return false;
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
    public record Inventory(SynchronizedWorkspace workspace, List<AdrFile> documents,
            String digest, long totalBytes) {
        public Inventory {
            documents = List.copyOf(documents);
        }
    }
}
