package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.repositorycontext.AdrDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.AdrStatusParser;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentBudgetPolicy;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentPriorityComparator;
import com.hopeful117.devlogai.repositorycontext.DocumentReferenceExtractor;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.retrieval.RetrievalTestCorpus;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0329 AC-1, AC-3, AC-5, AC-6: discovery and delivery under configured roots, from real files. */
class ConfigurableDocumentRootsTest {

    private static final String QUESTION = "courier ledger authorization";
    private static final DocumentRoots CUSTOM = new DocumentRoots("docs/architecture/adr", "docs/architecture/stories");
    private static final String BODY = "The courier ledger authorization.";

    @TempDir
    Path repository;

    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();

    @Test
    void aQuestionFindsTheDocumentsOfTheConfiguredRootsOnly() {
        write("docs/architecture/adr/ADR-001.md", "# ADR-001 Ledger\n\n" + BODY);
        write("docs/architecture/adr/ADR-073-courier-ledger.md", "# ADR-073 Courier\n\n" + BODY);
        write("docs/architecture/stories/0007-courier/story.md", "# Story 0007\n\n" + BODY);
        write("docs/decisions/ADR-002.md", "# ADR-002 Old\n\n" + BODY);
        write("docs/stories/0008-old/story.md", "# Story 0008\n\n" + BODY);

        var result = collect(CUSTOM);

        assertThat(paths(result)).containsExactlyInAnyOrder("docs/architecture/adr/ADR-001.md",
                "docs/architecture/adr/ADR-073-courier-ledger.md", "docs/architecture/stories/0007-courier/story.md");
        assertThat(result.evidence()).extracting(RepositoryEvidence::kind)
                .contains("ADR_DOCUMENT", "STORY_DOCUMENT");
        assertThat(result.warnings()).noneMatch(warning -> warning.contains("ROOT_NOT_FOUND"));

        assertThat(paths(collect(DocumentRoots.DEFAULT))).containsExactlyInAnyOrder(
                "docs/decisions/ADR-002.md", "docs/stories/0008-old/story.md");
    }

    @Test
    void aNumberUsedTwiceLeavesBothAdrsOutWithAWarning() {
        write("docs/architecture/adr/ADR-004.md", "# ADR-004\n\n" + BODY);
        write("docs/architecture/adr/ADR-004-again.md", "# ADR-004\n\n" + BODY);
        write("docs/architecture/adr/ADR-005-kept.md", "# ADR-005\n\n" + BODY);
        write("docs/architecture/stories/0007-courier/story.md", "# Story 0007\n\n" + BODY);

        var result = collect(CUSTOM);

        assertThat(paths(result)).contains("docs/architecture/adr/ADR-005-kept.md")
                .noneMatch(path -> path.contains("ADR-004"));
        assertThat(result.warnings()).contains("ADR_DUPLICATE_NUMBER:004");
    }

    @Test
    void aConfiguredRootThatIsAbsentIsNamedAndADefaultOneIsNot() {
        write("docs/decisions/ADR-002.md", "# ADR-002\n\n" + BODY);

        assertThat(collect(CUSTOM).warnings()).contains(
                "ADR_LEXICAL_DISCOVERY_OMITTED:ADR_ROOT_NOT_FOUND",
                "STORY_LEXICAL_DISCOVERY_OMITTED:STORY_ROOT_NOT_FOUND");
        assertThat(collect(DocumentRoots.DEFAULT).warnings())
                .noneMatch(warning -> warning.contains("ROOT_NOT_FOUND"));
    }

    @Test
    void aRootBehindASymbolicLinkIsNeverRead() throws IOException {
        write("outside/ADR-001.md", "# ADR-001\n\n" + BODY);
        Files.createDirectories(repository.resolve("docs/architecture"));
        Files.createSymbolicLink(repository.resolve("docs/architecture/adr"), repository.resolve("outside"));

        var result = collect(CUSTOM);

        assertThat(paths(result)).isEmpty();
        assertThat(result.warnings()).contains("ADR_LEXICAL_DISCOVERY_OMITTED:UNSAFE_ADR_INVENTORY_PATH");
    }

    @Test
    void aReferencedAdrIsDeliveredByItsNumberWhateverItsSlug() {
        write("docs/architecture/adr/ADR-073-courier-ledger.md", "# ADR-073 Courier\n\nnothing else");
        write("docs/architecture/stories/0007-courier/story.md", "# Story 0007\n\nSee ADR-073.");
        var story = new com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot.EngineeringStorySnapshot(
                UUID.randomUUID(), projectId, 7, "Courier", "REGISTERED",
                "docs/architecture/stories/0007-courier/story.md", null, null, java.time.Instant.EPOCH, null);

        var base = request();
        var analysis = base.analysisContext();
        var withStory = new ContextRequest(new com.hopeful117.devlogai.analysis.context.AnalysisContext(
                analysis.project(), analysis.analysis(), null, List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), null, List.of(), List.of(), List.of(), List.of(story), List.of()),
                base.intent(), null, List.of(), base.contextPlan(), base.budget(), base.revisionScope());

        var result = collector(CUSTOM).collectWithDiagnostics(withStory);

        assertThat(paths(result)).contains("docs/architecture/adr/ADR-073-courier-ledger.md");
    }

    @Test
    void aRootOutsideTheRepositoryIsRefused() {
        for (String root : List.of("", "/etc", "../docs", "docs/../..", "docs//adr", ".git/adr", "docs\\adr",
                "docs/a b", "docs/:(glob)", "x".repeat(256))) {
            assertThatThrownBy(() -> DocumentRoots.normalize(root)).as(root)
                    .isInstanceOf(IllegalArgumentException.class);
        }
        assertThat(DocumentRoots.normalize(" docs/architecture/adr/ ")).isEqualTo("docs/architecture/adr");
    }

    @Test
    void onlyADirectChildOfTheRootWithANumberIsAnAdr() {
        String root = "docs/architecture/adr";
        assertThat(DocumentCorpus.ADR.documentNumber(root, root + "/ADR-073-a-slug_v1.2.md")).contains("073");
        assertThat(DocumentCorpus.ADR.documentNumber(root, root + "/ADR-073.md")).contains("073");
        for (String path : List.of(root + "/old/ADR-073-x.md", root + "/ADR-07.md", root + "/ADR-073x.md",
                root + "/ADR-073-.md", root + "/ADR-073-a@b.md", "docs/decisions/ADR-073.md")) {
            assertThat(DocumentCorpus.ADR.documentNumber(root, path)).as(path).isEmpty();
        }
        // Nested slugged files are ignored, as they were; a nested plain one still refuses the inventory.
        assertThat(DocumentCorpus.ADR.claims(root, root + "/old/ADR-073-x.md")).isFalse();
        assertThat(DocumentCorpus.ADR.claims(root, root + "/old/ADR-073.md")).isTrue();
    }

    private RepositoryContextCollector.CollectionResult collect(DocumentRoots roots) {
        return collector(roots).collectWithDiagnostics(request());
    }

    private ContextRequest request() {
        return RetrievalTestCorpus.request(projectId, sourceId, "abc123", QUESTION);
    }

    private DocumentBodyCollector collector(DocumentRoots roots) {
        DocumentRootsResolver resolver = ignored -> roots;
        SecureRepositoryContentReader reader = new SecureRepositoryContentReader(new CollectorLimits());
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = Source.builder().id(sourceId).build();
        when(sources.findById(sourceId)).thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123"))
                .thenReturn(new SynchronizedWorkspace(sourceId, repository, "abc123"));
        EngineeringStoryRepository stories = mock(EngineeringStoryRepository.class);
        DocumentBudgetPolicy budget = mock(DocumentBudgetPolicy.class);
        when(budget.maxCharactersPerDocument()).thenReturn(4000);
        when(budget.maxSelectedDocuments()).thenReturn(10);
        when(budget.maxTotalCharacters()).thenReturn(20000);

        AdrDocumentDiscoveryIndex adrs = new AdrDocumentDiscoveryIndex(reader);
        adrs.setDocumentRoots(resolver);
        StoryDocumentDiscoveryIndex storyIndex = new StoryDocumentDiscoveryIndex(reader);
        storyIndex.setDocumentRoots(resolver);
        StoryLexicalDiscovery discovery = new StoryLexicalDiscovery(storyIndex, stories, true, 2);
        discovery.setDocumentRoots(resolver);
        DocumentBodyCollector collector = new DocumentBodyCollector(reader, sources, workspaces, stories,
                new DocumentReferenceExtractor(), new AdrStatusParser(), budget, new DocumentPriorityComparator(),
                new EvidenceFactory(), null, adrs);
        collector.setStoryDiscovery(discovery);
        collector.setDocumentRoots(resolver);
        return collector;
    }

    private static List<String> paths(RepositoryContextCollector.CollectionResult result) {
        return result.evidence().stream().map(item -> item.extractionMetadata().get("documentPath")).toList();
    }

    private void write(String path, String content) {
        RetrievalTestCorpus.write(repository, path, content);
    }
}
