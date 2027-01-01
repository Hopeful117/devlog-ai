package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.retrieval.RetrievalTestCorpus;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.service.CorpusDigestService.Match;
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
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0329 rules 2 to 4: the Git inventory and the index equivalence follow the configured root. */
class ConfiguredRootInventoryTest {

    private static final String ROOT = "docs/architecture/adr";

    @TempDir
    Path workspaces;

    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private final AtomicReference<DocumentRoots> roots = new AtomicReference<>(new DocumentRoots(ROOT, null));
    private Path repository;
    private RepositoryDocumentInventory inventory;
    private CorpusDigestService digests;

    @BeforeEach
    void setUp() {
        repository = RetrievalTestCorpus.repository(workspaces, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)).thenReturn(Optional.of(
                Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).active(true).build()));
        DocumentGitObjectReader git = new DocumentGitObjectReader(workspaces, Duration.ofSeconds(10));
        inventory = new RepositoryDocumentInventory(sources, git);
        inventory.setDocumentRoots(ignored -> roots.get());
        digests = new CorpusDigestService(git);
        digests.setDocumentRoots(ignored -> roots.get());
    }

    @Test
    void readsTheConfiguredRootWithSluggedNamesAndWithoutDuplicatedNumbers() {
        write(ROOT + "/ADR-001.md", "# ADR-001\n");
        write(ROOT + "/ADR-073-authentication.md", "# ADR-073\n");
        write(ROOT + "/ADR-004.md", "# ADR-004\n");
        write(ROOT + "/ADR-004-again.md", "# ADR-004\n");
        write("docs/decisions/ADR-009.md", "# ADR-009\n");
        String revision = RetrievalTestCorpus.commit(repository);

        var result = inventory.inventory(ADR, projectId, sourceId, revision);

        assertThat(result.documents()).extracting(RepositoryDocumentInventory.DocumentFile::path)
                .containsExactlyInAnyOrder(ROOT + "/ADR-001.md", ROOT + "/ADR-073-authentication.md");
        var slugged = result.documents().stream().filter(file -> file.number().equals("073")).findFirst()
                .orElseThrow();
        assertThat(inventory.readDocument(ADR, projectId, sourceId, revision, slugged).content())
                .isEqualTo("# ADR-073\n");
    }

    @Test
    void aGenerationOfAnotherRootNeverServesEvenAtItsOwnCommitAndWhenEmpty() {
        write("src/Main.java", "class Main {}");
        String revision = RetrievalTestCorpus.commit(repository);
        // Built on the default root, where this repository has nothing.
        var empty = RetrievalCorpusGeneration.builder().sourceRepositoryId(sourceId).corpus(ADR)
                .targetRevision(revision).corpusDigest(CorpusDigestService.digestOf(java.util.List.of())).build();

        assertThat(digests.compare(empty, revision)).isEqualTo(Match.DIFFERENT);

        roots.set(DocumentRoots.DEFAULT);
        assertThat(digests.compare(empty, revision)).isEqualTo(Match.IDENTICAL);
    }

    @Test
    void aMissingConfiguredRootFailsInsteadOfGivingAnEmptyCorpus() {
        write("src/Main.java", "class Main {}");
        String revision = RetrievalTestCorpus.commit(repository);

        assertThatThrownBy(() -> inventory.inventory(ADR, projectId, sourceId, revision))
                .hasMessageContaining("configured root does not exist");
        assertThat(digests.digest(sourceId, ADR, revision)).isEmpty();

        roots.set(DocumentRoots.DEFAULT);
        assertThat(inventory.inventory(ADR, projectId, sourceId, revision).documents()).isEmpty();
    }

    @Test
    void aSymbolicLinkAnywhereOnTheRootIsRefused() throws IOException {
        write("outside/adr/ADR-001.md", "# ADR-001\n");
        Files.createDirectories(repository.resolve("docs"));
        Files.createSymbolicLink(repository.resolve("docs/architecture"), Path.of("../outside"));
        String revision = RetrievalTestCorpus.commit(repository);

        assertThatThrownBy(() -> inventory.inventory(ADR, projectId, sourceId, revision))
                .hasMessageContaining("not a regular Git tree");
    }

    private void write(String path, String content) {
        RetrievalTestCorpus.write(repository, path, content);
    }
}
