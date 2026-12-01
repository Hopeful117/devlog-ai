package com.hopeful117.devlogai.storycontextanalysis.investigation;

import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.GitWorkspaceManager;
import com.hopeful117.devlogai.collection.workspace.ProcessGitCommandExecutor;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.evidence.resolution.CanonicalEvidenceReferenceParser;
import com.hopeful117.devlogai.evidence.resolution.EvidenceFamilyResolver;
import com.hopeful117.devlogai.evidence.resolution.EvidenceResolutionFacade;
import com.hopeful117.devlogai.evidence.resolution.PinnedDocumentEvidenceResolver;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.projectcontext.ProjectContextProvider;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot;
import com.hopeful117.devlogai.projectcontext.RepositoryContextAdapter;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.source.entity.GitProvider;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class PinnedInvestigationGitIntegrationTest {
    private static final String PROJECT_SLUG = "pinned-range-fixture";
    private static final String PATH_PREFIX = "src";
    private static final int LINE = 200;

    @TempDir
    Path temp;

    @Test
    void sourceAndTestRangesComeFromPinnedCommitNotHeadOrMutableWorkspace() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Path bare = temp.resolve("remote.git");
        Path author = temp.resolve("author");
        Files.createDirectories(author);
        git(temp, "init", "--bare", "--initial-branch=main", bare.toString());
        git(author, "init", "--initial-branch=main");
        git(author, "config", "user.name", "Fixture");
        git(author, "config", "user.email", "fixture@example.test");

        String sourceA = fileWithMarker("PINNED_SOURCE_A");
        String testA = fileWithMarker("PINNED_TEST_A");
        write(author, "src/Example.java", sourceA);
        write(author, "src/test/ExampleTest.java", testA);
        String revisionA = commitAndPush(author, bare, "revision A");

        write(author, "src/Example.java", fileWithMarker("CURRENT_HEAD_SOURCE_B"));
        write(author, "src/test/ExampleTest.java", fileWithMarker("CURRENT_HEAD_TEST_B"));
        String revisionB = commitAndPush(author, bare, "revision B");
        assertThat(revisionB).isNotEqualTo(revisionA);
        assertThat(git(author, "rev-parse", "HEAD")).isEqualTo(revisionB);

        Source source = Source.builder().id(sourceId).project(Project.builder().id(projectId).build())
                .type(SourceType.GIT_REPOSITORY).name("synthetic").active(true)
                .repositoryUrl(bare.toUri().toString()).defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).build();
        SourceRepository sourceRepository = mock(SourceRepository.class);
        when(sourceRepository.findById(sourceId)).thenReturn(java.util.Optional.of(source));

        Path workspaces = temp.resolve("resolver-workspaces");
        WorkspaceManager workspaceManager = new GitWorkspaceManager(
                workspaces.toString(), new ProcessGitCommandExecutor());
        EvidenceResolutionFacade resolver = new EvidenceResolutionFacade(
                new CanonicalEvidenceReferenceParser(),
                List.<EvidenceFamilyResolver>of(new PinnedDocumentEvidenceResolver(
                        sourceRepository, workspaceManager, new SecureRepositoryContentReader(new CollectorLimits()))));

        ProjectContextProvider projectContextProvider = mock(ProjectContextProvider.class);
        RepositoryContextAdapter contextAdapter = mock(RepositoryContextAdapter.class);
        ProjectContextSnapshot projectSnapshot = mock(ProjectContextSnapshot.class);
        when(projectContextProvider.build(projectId)).thenReturn(projectSnapshot);

        for (var file : List.of(
                new FixtureFile("SOURCE_FILE", "src/Example.java", "PINNED_SOURCE_A", "CURRENT_HEAD_SOURCE_B"),
                new FixtureFile("TEST_FILE", "src/test/ExampleTest.java", "PINNED_TEST_A", "CURRENT_HEAD_TEST_B"))) {
            var action = new ReadEvidenceRangeRequest(
                    "read-" + file.kind(), PROJECT_SLUG, revisionA,
                    "read pinned marker", file.path(), LINE, LINE, 1, 10_000, 2_000);
            RepositoryEvidence initiallyTruncated = evidence(
                    sourceId, file.kind(), file.path(), revisionA, prefix(file.expectedA()));
            RepositoryContext initialContext = context(projectId, sourceId, revisionA, initiallyTruncated);
            when(contextAdapter.buildRepositoryContext(eq(projectId), eq(action.purpose()), eq(projectSnapshot),
                    eq(List.of(file.path())), any(), isNull(), eq(revisionA))).thenReturn(initialContext);

            InvestigationCapabilityExecutionService service = new InvestigationCapabilityExecutionService(
                    projectContextProvider, contextAdapter, resolver);
            var result = service.execute(projectId, UUID.randomUUID(), action,
                    new InvestigationScope(PROJECT_SLUG, revisionA, List.of(PATH_PREFIX)),
                    new InvestigationBudget(4, 3, 10, 100_000, 10_000, 60_000, 4_000),
                    InvestigationUsage.empty(), Set.of());

            assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
            assertThat(result.revision()).isEqualTo(revisionA);
            assertThat(result.evidence()).singleElement().satisfies(item -> {
                assertThat(item.content()).contains(file.expectedA()).doesNotContain(file.headB());
                assertThat(item.startLine()).isEqualTo(LINE);
                assertThat(item.endLine()).isEqualTo(LINE);
                assertThat(item.path()).isEqualTo(file.path());
                assertThat(item.revision()).isEqualTo(revisionA);
                assertThat(item.sourceType()).isEqualTo("GIT");
                assertThat(item.identifier()).isEqualTo(file.path());
                assertThat(item.citable()).isTrue();
                assertThat((long) item.content().getBytes(java.nio.charset.StandardCharsets.UTF_8).length)
                        .isLessThanOrEqualTo(action.maximumBytes());
                assertThat(item.content().length()).isLessThan(2_000);
            });

            // Deliberately dirty the resolver's mutable checkout. The next pinned
            // synchronize must discard it before the secure reader reads the file.
            Path mutable = workspaces.resolve(sourceId.toString()).resolve(file.path());
            Files.writeString(mutable, file.headB() + "\nMUTABLE_WORKTREE_CONTENT\n");
            var repeated = service.execute(projectId, UUID.randomUUID(), action,
                    new InvestigationScope(PROJECT_SLUG, revisionA, List.of(PATH_PREFIX)),
                    new InvestigationBudget(4, 3, 10, 100_000, 10_000, 60_000, 4_000),
                    InvestigationUsage.empty(), Set.of());
            assertThat(repeated.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.RESULTS);
            assertThat(repeated.evidence()).singleElement().satisfies(item ->
                    assertThat(item.content()).contains(file.expectedA())
                            .doesNotContain(file.headB(), "MUTABLE_WORKTREE_CONTENT"));
            assertThat(initiallyTruncated.content().text()).doesNotContain(file.expectedA());
        }
    }

    @Test
    void unavailablePinnedRevisionFailsClosedWithoutHeadFallback() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Path bare = temp.resolve("unavailable.git");
        Path author = temp.resolve("author");
        Files.createDirectories(author);
        git(temp, "init", "--bare", "--initial-branch=main", bare.toString());
        git(author, "init", "--initial-branch=main");
        git(author, "config", "user.name", "Fixture");
        git(author, "config", "user.email", "fixture@example.test");
        write(author, "src/Example.java", fileWithMarker("ONLY_HEAD"));
        String head = commitAndPush(author, bare, "only available revision");

        Source source = Source.builder().id(sourceId).project(Project.builder().id(projectId).build())
                .type(SourceType.GIT_REPOSITORY).name("synthetic").active(true)
                .repositoryUrl(bare.toUri().toString()).defaultBranch("main")
                .provider(GitProvider.GENERIC_GIT).build();
        SourceRepository sourceRepository = mock(SourceRepository.class);
        when(sourceRepository.findById(sourceId)).thenReturn(java.util.Optional.of(source));
        Path workspaces = temp.resolve("unavailable-workspaces");
        EvidenceResolutionFacade resolver = new EvidenceResolutionFacade(
                new CanonicalEvidenceReferenceParser(),
                List.<EvidenceFamilyResolver>of(new PinnedDocumentEvidenceResolver(
                        sourceRepository,
                        new GitWorkspaceManager(workspaces.toString(), new ProcessGitCommandExecutor()),
                        new SecureRepositoryContentReader(new CollectorLimits()))));
        ProjectContextProvider contextProvider = mock(ProjectContextProvider.class);
        RepositoryContextAdapter contextAdapter = mock(RepositoryContextAdapter.class);
        ProjectContextSnapshot snapshot = mock(ProjectContextSnapshot.class);
        when(contextProvider.build(projectId)).thenReturn(snapshot);
        String unavailable = "f".repeat(40);
        var action = new ReadEvidenceRangeRequest("read-unavailable", PROJECT_SLUG, unavailable,
                "must not fall back", "src/Example.java", LINE, LINE, 1, 10_000, 2_000);
        RepositoryEvidence evidence = evidence(sourceId, "SOURCE_FILE", action.path(),
                unavailable, prefix("ONLY_HEAD"));
        when(contextAdapter.buildRepositoryContext(eq(projectId), eq(action.purpose()), eq(snapshot),
                eq(List.of(action.path())), any(), isNull(), eq(unavailable)))
                .thenReturn(context(projectId, sourceId, unavailable, evidence));

        var result = new InvestigationCapabilityExecutionService(contextProvider, contextAdapter, resolver)
                .execute(projectId, UUID.randomUUID(), action,
                        new InvestigationScope(PROJECT_SLUG, unavailable, List.of(PATH_PREFIX)),
                        new InvestigationBudget(4, 3, 10, 100_000, 10_000, 60_000, 4_000),
                        InvestigationUsage.empty(), Set.of());

        assertThat(head).isNotEqualTo(unavailable);
        assertThat(result.outcome()).isEqualTo(InvestigationCapabilityResult.Outcome.UNAVAILABLE);
        assertThat(result.evidence()).isEmpty();
    }

    private RepositoryEvidence evidence(
            UUID sourceId, String kind, String path, String revision, String prefix) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE, kind,
                "document:" + sourceId + ":" + path + "@" + revision, "bounded initial prefix",
                Instant.EPOCH, EvidenceScore.unscored(), List.of(),
                new RepositoryEvidence.EvidenceProvenance("GIT", sourceId.toString(), path, path),
                Map.of("resolvedRevision", revision, "sourceId", sourceId.toString()), 1, List.of(),
                new RepositoryEvidenceContent(RepositoryEvidenceContent.Status.TRUNCATED,
                        prefix, "CONTENT_TRUNCATED", null, null, revision));
    }

    private RepositoryContext context(UUID projectId, UUID sourceId, String revision,
                                      RepositoryEvidence evidence) {
        return new RepositoryContext("v1", null, List.of(), "v1", List.of(), List.of(evidence),
                Map.of(), RepositoryContextDiagnostics.empty(),
                new RepositoryContext.ContextBudget(10, 2_000, 10, 10_000),
                0, 0, 0, false, List.of(), List.of(), "initial-context-digest", List.of(),
                new RepositoryRevisionScope(projectId, sourceId, revision, temp, "TEST_GIT"));
    }

    private static String fileWithMarker(String marker) {
        return java.util.stream.IntStream.rangeClosed(1, 500)
                .mapToObj(line -> line == LINE
                        ? "LINE-" + line + "-" + marker
                        : "LINE-" + line + "-" + "x".repeat(32))
                .collect(java.util.stream.Collectors.joining("\n"));
    }

    private static String prefix(String marker) {
        return fileWithMarker(marker).substring(0, 4_000);
    }

    private static void write(Path root, String relative, String text) throws IOException {
        Path file = root.resolve(relative);
        Files.createDirectories(file.getParent());
        Files.writeString(file, text);
    }

    private static String commitAndPush(Path author, Path bare, String message) throws Exception {
        git(author, "add", ".");
        git(author, "commit", "-m", message);
        String revision = git(author, "rev-parse", "HEAD");
        if (!Files.exists(author.resolve(".git/config"))
                || git(author, "remote").isBlank()) {
            git(author, "remote", "add", "origin", bare.toUri().toString());
        }
        git(author, "push", "origin", "main");
        return revision;
    }

    private static String git(Path cwd, String... arguments) throws Exception {
        var command = new java.util.ArrayList<String>();
        command.add("git");
        command.addAll(List.of(arguments));
        Process process = new ProcessBuilder(command).directory(cwd.toFile())
                .redirectErrorStream(true).start();
        String output = new String(process.getInputStream().readAllBytes(),
                java.nio.charset.StandardCharsets.UTF_8);
        int exit = process.waitFor();
        if (exit != 0) throw new IllegalStateException("Local fixture git failed: " + output);
        return output.trim();
    }

    private record FixtureFile(String kind, String path, String expectedA, String headB) { }
}
