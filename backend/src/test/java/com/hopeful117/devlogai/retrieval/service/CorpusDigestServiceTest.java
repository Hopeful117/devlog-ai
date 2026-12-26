package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.RetrievalTestCorpus;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.service.CorpusDigestService.Match;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.UUID;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR;
import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ENGINEERING_STORY;
import static org.assertj.core.api.Assertions.assertThat;

/** Story 0312 AC-4, AC-5, AC-7: equivalence of two revisions, over real Git repositories. */
class CorpusDigestServiceTest {

    private static final String ADR_1 = "docs/decisions/ADR-001.md";
    private static final String STORY_1 = "docs/stories/0001-first/story.md";

    @TempDir
    Path root;

    private final UUID sourceId = UUID.randomUUID();
    private Path repository;
    private CorpusDigestService digests;
    private String base;

    @BeforeEach
    void setUp() {
        repository = RetrievalTestCorpus.repository(root, sourceId);
        write(ADR_1, "# ADR-001 One\n");
        write("docs/decisions/ADR-002.md", "# ADR-002 Two\n");
        write(STORY_1, "# Story 0001\n");
        write("docs/stories/0001-first/implementation-report.md", "report");
        write("src/Main.java", "class Main {}");
        base = RetrievalTestCorpus.commit(repository);
        digests = new CorpusDigestService(new DocumentGitObjectReader(root, Duration.ofSeconds(10)));
    }

    @Test
    void changesOutsideTheCorpusAreIgnored() {
        write("src/Main.java", "class Main { int a; }");
        write("docs/decisions/README.md", "index");
        write("docs/stories/0001-first/implementation-report.md", "other report");
        write("docs/stories/notes.md", "notes");
        String next = RetrievalTestCorpus.commit(repository);

        assertThat(compare(ADR, next)).isEqualTo(Match.IDENTICAL);
        assertThat(compare(ENGINEERING_STORY, next)).isEqualTo(Match.IDENTICAL);
    }

    @Test
    void eachCorpusSeesOnlyItsOwnChanges() {
        write(STORY_1, "# Story 0001 changed\n");
        String story = RetrievalTestCorpus.commit(repository);
        assertThat(compare(ADR, story)).isEqualTo(Match.IDENTICAL);
        assertThat(compare(ENGINEERING_STORY, story)).isEqualTo(Match.DIFFERENT);

        write(STORY_1, "# Story 0001\n");
        write(ADR_1, "# ADR-001 changed\n");
        String adr = RetrievalTestCorpus.commit(repository);
        assertThat(compare(ADR, adr)).isEqualTo(Match.DIFFERENT);
        assertThat(compare(ENGINEERING_STORY, adr)).isEqualTo(Match.IDENTICAL);
    }

    @Test
    void addedRemovedAndRenamedDocumentsDiffer() throws IOException {
        write("docs/decisions/ADR-003.md", "# ADR-003 Three\n");
        assertThat(compare(ADR, RetrievalTestCorpus.commit(repository))).isEqualTo(Match.DIFFERENT);

        Files.delete(repository.resolve("docs/decisions/ADR-003.md"));
        assertThat(compare(ADR, RetrievalTestCorpus.commit(repository))).isEqualTo(Match.IDENTICAL);

        Files.delete(repository.resolve("docs/decisions/ADR-002.md"));
        assertThat(compare(ADR, RetrievalTestCorpus.commit(repository))).isEqualTo(Match.DIFFERENT);

        write("docs/decisions/ADR-004.md", "# ADR-002 Two\n");
        assertThat(compare(ADR, RetrievalTestCorpus.commit(repository))).isEqualTo(Match.DIFFERENT);

        Files.move(repository.resolve("docs/stories/0001-first"), repository.resolve("docs/stories/0001-renamed"));
        assertThat(compare(ENGINEERING_STORY, RetrievalTestCorpus.commit(repository))).isEqualTo(Match.DIFFERENT);
    }

    @Test
    void symbolicLinkInPlaceOfADocumentIsNeverTrusted() throws IOException {
        for (String path : new String[] {ADR_1, STORY_1}) {
            Files.delete(repository.resolve(path));
            Files.createSymbolicLink(repository.resolve(path), Path.of("/etc/hostname"));
        }
        String linked = RetrievalTestCorpus.commit(repository);

        assertThat(compare(ADR, linked)).isEqualTo(Match.UNAVAILABLE);
        assertThat(compare(ENGINEERING_STORY, linked)).isEqualTo(Match.UNAVAILABLE);
    }

    @Test
    void missingCommitMissingWorkspaceAndTimeoutAreUnavailable() {
        assertThat(compare(ADR, "f".repeat(40))).isEqualTo(Match.UNAVAILABLE);
        assertThat(compare(ADR, "not-a-commit")).isEqualTo(Match.UNAVAILABLE);
        assertThat(compare(ADR, null)).isEqualTo(Match.UNAVAILABLE);
        assertThat(digests.digest(UUID.randomUUID(), ADR, base)).isEmpty();
        var expired = new CorpusDigestService(new DocumentGitObjectReader(root, Duration.ZERO));
        assertThat(expired.digest(sourceId, ADR, base)).isEmpty();
    }

    @Test
    void equalRevisionsNeedNoGitReadAndKnownDigestsAreCached() throws IOException {
        var withoutGit = new CorpusDigestService(null);
        assertThat(withoutGit.compare(generation(ADR), base.toUpperCase())).isEqualTo(Match.IDENTICAL);

        write("src/Main.java", "class Other {}");
        String next = RetrievalTestCorpus.commit(repository);
        assertThat(compare(ADR, next)).isEqualTo(Match.IDENTICAL);
        Files.move(repository, root.resolve("moved"));
        assertThat(compare(ADR, next)).isEqualTo(Match.IDENTICAL);
        assertThat(compare(ENGINEERING_STORY, next)).isEqualTo(Match.UNAVAILABLE);
    }

    private Match compare(DocumentCorpus corpus, String revision) {
        return digests.compare(generation(corpus), revision);
    }

    private RetrievalCorpusGeneration generation(DocumentCorpus corpus) {
        return RetrievalCorpusGeneration.builder().sourceRepositoryId(sourceId).corpus(corpus)
                .targetRevision(base).build();
    }

    private void write(String path, String content) {
        RetrievalTestCorpus.write(repository, path, content);
    }
}
