package com.hopeful117.devlogai.repositorycontext;

import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

class StoryDocumentDiscoveryIndexTest {
    private static final String QUESTION = "courier ledger";

    @TempDir Path root;
    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private final StoryDocumentDiscoveryIndex index =
            new StoryDocumentDiscoveryIndex(new SecureRepositoryContentReader(new CollectorLimits()));

    @Test
    void indexesOnlyNumberedStoryDocuments() throws IOException {
        write("docs/stories/0007-valid/story.md");
        write("docs/stories/0007-valid/implementation-plan.md");
        write("docs/stories/0007-valid/nested/story.md");
        write("docs/stories/bugfix-something/story.md");
        write("docs/stories/12-short/story.md");
        write("docs/stories/0008-file.md");
        write("docs/decisions/ADR-001.md");
        Files.createDirectories(root.resolve("docs/stories/0009-without-document"));

        var result = search(root, "one");

        assertThat(result.complete()).isTrue();
        assertThat(result.hits()).singleElement().satisfies(hit -> {
            assertThat(hit.path()).isEqualTo("docs/stories/0007-valid/story.md");
            assertThat(hit.storyNumber()).isEqualTo("0007");
            assertThat(hit.matchedTerms()).isEqualTo(2);
        });
        assertThat(result.termWeights()).containsOnlyKeys("courier", "ledger");
    }

    @Test
    void refusesASymbolicStoryDirectory() throws IOException {
        Path outside = Files.createDirectories(root.resolve("outside"));
        Files.writeString(outside.resolve("story.md"), "courier ledger");
        Path repository = Files.createDirectories(root.resolve("repository"));
        Files.createDirectories(repository.resolve("docs/stories"));
        Files.createSymbolicLink(repository.resolve("docs/stories/0001-link"), outside);

        var result = search(repository, "one");

        assertThat(result.complete()).isFalse();
        assertThat(result.hits()).isEmpty();
        assertThat(result.omissionReason()).isEqualTo("STORY_DOCUMENT_UNSAFE_PATH");
    }

    @Test
    void separatesRevisionsAndRefusesAMismatchedWorkspace() throws IOException {
        write("docs/stories/0001-first/story.md");
        assertThat(search(root, "one").hits()).hasSize(1);
        write("docs/stories/0002-second/story.md");
        assertThat(search(root, "one").hits()).hasSize(1);
        assertThat(search(root, "two").hits()).hasSize(2);

        var mismatch = index.search(new RepositoryRevisionScope(projectId, UUID.randomUUID(), "one", root,
                RepositoryRevisionScope.SOURCE_REQUESTED), new SynchronizedWorkspace(sourceId, root, "one"), QUESTION);
        assertThat(mismatch.omissionReason()).isEqualTo("PINNED_SCOPE_MISMATCH");
    }

    private StoryDocumentDiscoveryIndex.SearchResult search(Path workspace, String revision) {
        return index.search(new RepositoryRevisionScope(projectId, sourceId, revision, workspace,
                        RepositoryRevisionScope.SOURCE_REQUESTED),
                new SynchronizedWorkspace(sourceId, workspace, revision), QUESTION);
    }

    private void write(String relative) throws IOException {
        Path path = root.resolve(relative);
        Files.createDirectories(path.getParent());
        Files.writeString(path, "# Title\n\nThe courier ledger.\n");
    }
}
