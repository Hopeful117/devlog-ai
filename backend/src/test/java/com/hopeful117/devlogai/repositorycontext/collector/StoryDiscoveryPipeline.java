package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryScanner;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot.EngineeringStorySnapshot;
import com.hopeful117.devlogai.repositorycontext.AdrDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.AdrStatusParser;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentBudgetPolicy;
import com.hopeful117.devlogai.repositorycontext.DocumentPriorityComparator;
import com.hopeful117.devlogai.repositorycontext.DocumentReferenceExtractor;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextEngine;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.StoryDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.capture.RetrievalCaptureService;
import com.hopeful117.devlogai.repositorycontext.enrichment.JavaDeclarationExtractor;
import com.hopeful117.devlogai.repositorycontext.enrichment.RepositoryContentPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.RepositorySymbolPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedContentAllocationPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedJavaSymbolEnricher;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedSymbolAllocationPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.DeterministicContextIntelligence;
import com.hopeful117.devlogai.repositorycontext.ranking.DeterministicEvidenceRanker;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.repositorycontext.selection.BudgetedDiverseEvidenceSelector;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.json.JsonMapper;

import java.nio.file.Path;
import java.time.Instant;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Test support for Story 0311: the real question-to-context pipeline (collectors, ranking,
 * selection, enrichment) over a directory, with production limits. Only the database and the
 * workspace checkout are replaced. The semantic collector is a mock, so any provider path is visible.
 */
final class StoryDiscoveryPipeline {
    static final String REVISION = "a".repeat(40);
    /** The production intent and profiles of a Story context analysis. */
    private static final IntentDefinition INTENT = new IntentDefinition("engineering-story-context-analysis", "v1",
            "Produce a structured, grounded analysis of an Engineering Story context for Discuss/Plan preparation.",
            List.of(), List.of(), Map.of(), "fixture-prompt",
            List.of("engineering-story-v1", "project-state-v1", "history-v1"));

    final UUID projectId;
    final UUID sourceId;
    private final String revision;
    final EngineeringStoryRepository registry = mock(EngineeringStoryRepository.class);
    final SemanticRetrievalContextCollector semantic;
    final DocumentBodyCollector documents;
    private final StoryLexicalDiscovery discovery;
    private final Path root;
    private final RepositoryContextEngine engine;
    private List<EngineeringStory> stories = List.of();

    /** @param maxDiscovered 0 turns the Story channel off */
    StoryDiscoveryPipeline(Path root, int maxDiscovered) {
        this(root, maxDiscovered, UUID.nameUUIDFromBytes("project".getBytes()),
                UUID.nameUUIDFromBytes("source".getBytes()), REVISION, mock(SemanticRetrievalContextCollector.class));
    }

    /** Story 0313: the same pipeline over an indexed repository and the real semantic collector. */
    StoryDiscoveryPipeline(Path root, int maxDiscovered, UUID projectId, UUID sourceId, String revision,
                           SemanticRetrievalContextCollector semantic) {
        this.root = root;
        this.projectId = projectId;
        this.sourceId = sourceId;
        this.revision = revision;
        this.semantic = semantic;
        CollectorLimits limits = new CollectorLimits();
        SecureRepositoryContentReader reader = new SecureRepositoryContentReader(limits);
        Source source = Source.builder().id(sourceId).active(true).type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findById(sourceId)).thenReturn(Optional.of(source));
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)).thenReturn(Optional.of(source));
        when(sources.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId)).thenReturn(List.of(source));
        when(workspaces.synchronize(any(), any()))
                .thenReturn(new SynchronizedWorkspace(sourceId, root, revision));

        documents = new DocumentBodyCollector(reader, sources, workspaces, registry,
                new DocumentReferenceExtractor(), new AdrStatusParser(), new DocumentBudgetPolicy(5, 4000, 12000),
                new DocumentPriorityComparator(), new EvidenceFactory(), new AdrDocumentDiscoveryIndex(reader),
                semantic, new RetrievalFusionService(1.0, 1.0));
        discovery = new StoryLexicalDiscovery(new StoryDocumentDiscoveryIndex(reader), registry,
                maxDiscovered > 0, Math.max(1, maxDiscovered));
        documents.setStoryDiscovery(discovery);
        RepositoryStructureCollector structure = new RepositoryStructureCollector(
                new SecureRepositoryScanner(limits), sources, workspaces, new EvidenceFactory());
        ReflectionTestUtils.invokeMethod(structure, "setContentReader", reader);
        JsonMapper json = JsonMapper.builder().build();
        RetrievalCaptureService capture = new RetrievalCaptureService(json);
        ReflectionTestUtils.setField(capture, "enabled", false);
        engine = new RepositoryContextEngine(
                // Production order (@Order): the document collector comes first.
                List.of(documents, new ProjectKnowledgeContextCollector(new EvidenceFactory()), structure),
                new DeterministicContextIntelligence(),
                new DeterministicEvidenceRanker(new RetrievalFusionService(1.0, 1.0)),
                new BudgetedDiverseEvidenceSelector(),
                new SelectedJavaSymbolEnricher(new RepositorySymbolPolicy(), new SelectedSymbolAllocationPolicy(),
                        new JavaDeclarationExtractor(), reader, sources, workspaces),
                new SelectedFileContentEnricher(new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                        reader, sources, workspaces),
                json, capture, 60, 500, 20, 6000);
    }

    static EngineeringStory story(int number, String path, StoryStatus status, Instant createdAt) {
        return story(number, "Story " + number, path, status, createdAt);
    }

    static EngineeringStory story(int number, String title, String path, StoryStatus status, Instant createdAt) {
        return EngineeringStory.builder().id(UUID.nameUUIDFromBytes(("story" + number).getBytes()))
                .storyNumber(number).title(title).storyPath(path).status(status)
                .createdAt(createdAt).build();
    }

    /** Story 0315: no discovered Story unless the best one is closer than the second by this distance. */
    StoryDiscoveryPipeline minDistanceGap(double gap) {
        discovery.setMinDistanceGap(gap);
        return this;
    }

    StoryDiscoveryPipeline registered(List<EngineeringStory> registered) {
        stories = registered;
        when(registry.findByProject_Id(projectId)).thenReturn(registered);
        when(registry.findByProject_IdOrderByCreatedAtDesc(projectId)).thenReturn(registered);
        return this;
    }

    /** The document collector alone, with its diagnostics and traces. */
    RepositoryContextCollector.CollectionResult collect(String question) {
        AnalysisContext analysis = analysis(null);
        return documents.collectWithDiagnostics(new ContextRequest(analysis, INTENT, null, List.of(),
                new DeterministicContextIntelligence().plan(analysis, INTENT),
                new RepositoryContext.ContextBudget(60, 500, 20, 6000), scope(null), question));
    }

    RepositoryContext ask(String question) {
        return ask(question, null, List.of(), List.of());
    }

    RepositoryContext ask(String question, EngineeringStory main, List<String> files, List<RepositoryEvidence> others) {
        return engine.build(analysis(main), INTENT, new UserGuidance(null, null, null, null, null, files), List.of(),
                others, scope(main), question);
    }

    /** Strict documentary lookup over the already checked out workspace. */
    RepositoryContext askStrict(String question) {
        return engine.buildDocumentary(analysis(null), INTENT, null, List.of(), scope(null), question,
                new SynchronizedWorkspace(sourceId, root, revision));
    }

    private RepositoryRevisionScope scope(EngineeringStory main) {
        return new RepositoryRevisionScope(projectId, sourceId, revision, root,
                RepositoryRevisionScope.SOURCE_REQUESTED, main == null ? null : main.getId());
    }

    private AnalysisContext analysis(EngineeringStory main) {
        List<EngineeringStorySnapshot> snapshots = (main != null ? List.of(main) : stories.stream()
                .sorted(Comparator.comparing(EngineeringStory::getCreatedAt).reversed()).limit(20).toList())
                .stream().map(this::snapshot).toList();
        return new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "Fixture", "fixture", null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.nameUUIDFromBytes("analysis".getBytes()),
                        AnalysisType.STORY_CONTEXT_ANALYSIS, "fixture", "v1", AnalysisStatus.IN_PROGRESS,
                        Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                null, List.of(), List.of(), List.of(), snapshots, List.of(), List.of());
    }

    private EngineeringStorySnapshot snapshot(EngineeringStory story) {
        return new EngineeringStorySnapshot(story.getId(), projectId, story.getStoryNumber(), story.getTitle(),
                story.getStatus().name(), story.getStoryPath(), null, null, story.getCreatedAt(), null);
    }

    /** Documents of a kind delivered in the final context with readable text. */
    static List<RepositoryEvidence> delivered(RepositoryContext context, String kind) {
        return context.evidence().stream()
                .filter(item -> kind.equals(item.kind()) && item.content() != null
                        && item.content().text() != null && !item.content().text().isBlank())
                .toList();
    }

    static List<String> paths(List<RepositoryEvidence> evidence) {
        return evidence.stream().map(item -> item.provenance().originatingFile()).toList();
    }
}
