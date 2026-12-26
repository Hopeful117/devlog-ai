package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class RepositoryDocumentInventoryTest {

    @TempDir
    Path root;

    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private Path repository;
    private SourceRepository sources;
    private RepositoryDocumentInventory inventory;

    @BeforeEach
    void setUp() throws Exception {
        repository = root.resolve(sourceId.toString());
        Files.createDirectories(repository);
        git("init", "-q", "-b", "main");
        git("config", "user.name", "ADR inventory test");
        git("config", "user.email", "adr-test@example.invalid");
        sources = mock(SourceRepository.class);
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        inventory = new RepositoryDocumentInventory(
                sources, new DocumentGitObjectReader(root, Duration.ofSeconds(10)));
    }

    @Test
    void readsExactCommitBWithoutChangingCheckoutAtA() throws Exception {
        write("docs/decisions/ADR-123.md", "version A");
        write("docs/decisions/ADR-125.md", "deleted in B");
        String revisionA = commit("A");

        write("docs/decisions/ADR-123.md", "version B");
        write("docs/decisions/ADR-124.md", "added in B");
        Files.delete(repository.resolve("docs/decisions/ADR-125.md"));
        String revisionB = commit("B");
        git("checkout", "--detach", revisionA);
        String before = workspaceState();

        var result = inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, revisionB);

        assertThat(result.commit().objectId()).isEqualTo(revisionB);
        assertThat(result.documents()).extracting(RepositoryDocumentInventory.DocumentFile::path)
                .containsExactly("docs/decisions/ADR-123.md", "docs/decisions/ADR-124.md");
        assertThat(inventory.readDocument(DocumentCorpus.ADR,
                projectId, sourceId, revisionB, result.documents().getFirst()).content())
                .isEqualTo("version B");
        assertThat(workspaceState()).isEqualTo(before);
        assertThat(git("status", "--porcelain")).isEmpty();
    }

    @Test
    void rejectsUnavailableCommitWithoutChangingWorkspace() throws Exception {
        write("docs/decisions/ADR-123.md", "present");
        commit("present");
        String before = workspaceState();

        assertThatThrownBy(() -> inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, "f".repeat(40)))
                .isInstanceOf(IllegalStateException.class);

        assertThat(workspaceState()).isEqualTo(before);
    }

    @Test
    void rejectsSymlinkAdrInsteadOfFollowingItsTarget() throws Exception {
        Path outside = root.resolve("outside.md");
        Files.writeString(outside, "outside content");
        Path link = repository.resolve("docs/decisions/ADR-123.md");
        Files.createDirectories(link.getParent());
        Files.createSymbolicLink(link, outside);
        String revision = commit("symlink");
        String before = workspaceState();

        assertThatThrownBy(() -> inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, revision))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("unsafe Git entry");
        assertThat(workspaceState()).isEqualTo(before);
        assertThat(Files.readString(outside)).isEqualTo("outside content");
    }

    @Test
    void rejectsAdrSubmoduleEntry() throws Exception {
        Path nested = root.resolve("nested");
        Files.createDirectories(nested);
        gitAt(nested, "init", "-q");
        gitAt(nested, "config", "user.name", "ADR inventory test");
        gitAt(nested, "config", "user.email", "adr-test@example.invalid");
        Files.writeString(nested.resolve("file"), "submodule");
        gitAt(nested, "add", "file");
        gitAt(nested, "commit", "-qm", "submodule");
        String submoduleCommit = gitAt(nested, "rev-parse", "HEAD");

        write("docs/decisions/ADR-123.md", "placeholder");
        git("add", "docs/decisions/ADR-123.md");
        git("commit", "-qm", "base");
        git("update-index", "--add", "--cacheinfo",
                "160000," + submoduleCommit + ",docs/decisions/ADR-123.md");
        git("commit", "-qm", "submodule entry");
        String revision = git("rev-parse", "HEAD");
        String before = workspaceState();

        assertThatThrownBy(() -> inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, revision))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("unsafe Git entry");
        assertThat(workspaceState()).isEqualTo(before);
    }

    @Test
    void rejectsTreeOutputLimitInsteadOfAcceptingPartialEnumeration() throws Exception {
        write("docs/decisions/ADR-123.md", "present");
        String revision = commit("present");
        String before = workspaceState();
        RepositoryDocumentInventory bounded = new RepositoryDocumentInventory(
                sources, new DocumentGitObjectReader(root, Duration.ofSeconds(10), 1));

        assertThatThrownBy(() -> bounded.inventory(DocumentCorpus.ADR, projectId, sourceId, revision))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("output limit");
        assertThat(workspaceState()).isEqualTo(before);
    }

    @Test
    void rejectsInventoryBeyondExistingDocumentLimit() throws Exception {
        for (int i = 0; i < 513; i++) {
            write("docs/decisions/ADR-%03d.md".formatted(i), "x");
        }
        String revision = commit("many ADRs");

        assertThatThrownBy(() -> inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, revision))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("document limit");
    }

    @Test
    void distinguishesAnEstablishedEmptyDirectoryFromAReadFailure() throws Exception {
        Files.createDirectories(repository.resolve("docs/decisions"));
        String revision = commit("empty ADR directory");

        var result = inventory.inventory(DocumentCorpus.ADR, projectId, sourceId, revision);

        assertThat(result.documents()).isEmpty();
        assertThat(result.digest()).hasSize(64);
    }

    @Test
    void rejectsInvalidQueuedPathBeforeReadingGit() {
        var invalid = new RepositoryDocumentInventory.DocumentFile(
                "docs/decisions/../ADR-123.md", "123", "a".repeat(64),
                RepositoryDocumentInventory.canonicalSourceId(
                        projectId, sourceId, "docs/decisions/../ADR-123.md"));

        assertThatThrownBy(() -> inventory.readDocument(DocumentCorpus.ADR, projectId, sourceId, "a".repeat(40), invalid))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("identity");
    }

    @Test
    void hangingGitProcessIsKilledAtTheDeadline() throws Exception {
        write("docs/decisions/ADR-123.md", "content");
        String revision = commit("A");
        Path config = repository.resolve(".git/config");
        Files.delete(config);
        // Git blocks when it opens a configuration pipe that nobody writes to.
        assertThat(new ProcessBuilder("mkfifo", config.toString()).start().waitFor()).isZero();
        var reader = new DocumentGitObjectReader(root, Duration.ofMillis(500));

        assertThatThrownBy(() -> reader.resolve(sourceId, revision, Duration.ofSeconds(5)))
                .hasMessage("Git read timed out");

        for (int i = 0; i < 50 && gitProcessAlive(); i++) Thread.sleep(20);
        assertThat(gitProcessAlive()).isFalse();
    }

    private boolean gitProcessAlive() {
        return ProcessHandle.current().descendants().anyMatch(ProcessHandle::isAlive);
    }

    private void write(String relativePath, String content) throws IOException {
        Path path = repository.resolve(relativePath);
        Files.createDirectories(path.getParent());
        Files.writeString(path, content);
    }

    private String commit(String message) throws Exception {
        git("add", "-A");
        git("commit", "--allow-empty", "-qm", message);
        return git("rev-parse", "HEAD");
    }

    private String workspaceState() throws Exception {
        return git("rev-parse", "HEAD") + "\n"
                + git("ls-files", "--stage") + "\n"
                + git("status", "--porcelain") + "\n"
                + git("diff", "--binary");
    }

    private String git(String... args) throws Exception {
        return gitAt(repository, args);
    }

    private static String gitAt(Path cwd, String... args) throws Exception {
        List<String> command = new java.util.ArrayList<>();
        command.add("git");
        command.addAll(List.of(args));
        Process process = new ProcessBuilder(command).directory(cwd.toFile())
                .redirectErrorStream(true).start();
        if (!process.waitFor(10, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            throw new IllegalStateException("Test Git command timed out");
        }
        String output = new String(process.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8)
                .trim();
        if (process.exitValue() != 0) {
            throw new IllegalStateException("Test Git command failed: " + output);
        }
        return output;
    }
}
