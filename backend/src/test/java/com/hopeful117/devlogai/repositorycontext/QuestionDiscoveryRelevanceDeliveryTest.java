package com.hopeful117.devlogai.repositorycontext;

import java.text.Normalizer;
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
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryStructureCollector;
import com.hopeful117.devlogai.repositorycontext.enrichment.RepositoryContentPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedContentAllocationPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.intelligence.DeterministicContextIntelligence;
import com.hopeful117.devlogai.repositorycontext.ranking.DeterministicEvidenceRanker;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.repositorycontext.selection.BudgetedDiverseEvidenceSelector;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.test.util.ReflectionTestUtils;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Follows a discovered file through the real collector, ranker, selector and
 * enricher: what discovery learned from its content must still count when the
 * six content places are handed out.
 */
class QuestionDiscoveryRelevanceDeliveryTest {
    private static final String REVISION = "pinned-fixture-revision";
    private static final String ROOT = "module/src/main/java/";
    private static final String ANSWER = ROOT + "Zulu.java";
    private static final String QUESTION =
            "Which parcel carrier, depot, label, weight, customs, pallet and invoice are kept?";
    /** Each name shares two question words; no body says anything about the others. */
    private static final List<String> INCIDENTAL = List.of(
            "ParcelCarrier", "DepotLabel", "WeightCustoms", "PalletInvoice",
            "CarrierDepot", "LabelWeight", "CustomsPallet", "InvoiceParcel");

    @TempDir Path workspace;
    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private RepositoryStructureCollector collector;
    private SelectedFileContentEnricher enricher;
    private RepositoryContentPolicy contentPolicy;

    @BeforeEach
    void setUp() throws IOException {
        for (String name : INCIDENTAL) {
            write(ROOT + name + ".java", "class " + name + " {\n    int unused;\n}\n");
        }
        for (int index = 0; index < 20; index++) {
            write(ROOT + "Filler" + index + ".java", "class Filler" + index + " {}\n");
        }
        write(ANSWER, """
                class Zulu {
                    void keep() {
                        store(parcel, carrier, depot, label, weight, customs, pallet, invoice);
                    }
                }
                """);
        Source source = Source.builder().id(sourceId).active(true).type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)).thenReturn(Optional.of(source));
        when(sources.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId)).thenReturn(List.of(source));
        when(workspaces.synchronize(any(), any()))
                .thenReturn(new SynchronizedWorkspace(sourceId, workspace, REVISION));
        CollectorLimits limits = new CollectorLimits();
        SecureRepositoryContentReader reader = new SecureRepositoryContentReader(limits);
        collector = new RepositoryStructureCollector(
                new SecureRepositoryScanner(limits), sources, workspaces, new EvidenceFactory());
        ReflectionTestUtils.invokeMethod(collector, "setContentReader", reader);
        contentPolicy = new RepositoryContentPolicy();
        enricher = new SelectedFileContentEnricher(contentPolicy,
                new SelectedContentAllocationPolicy(), reader, sources, workspaces);
    }

    @Test
    void aFileWhoseContentAnswersTheQuestionPrecedesFilesSharingOnlyIncidentalWords() {
        List<RepositoryEvidence> selected = deliver(QUESTION, List.of());

        RepositoryEvidence answer = find(selected, ANSWER);
        assertNotNull(answer, "the best discovery match must be selected");
        assertEquals(1, answer.content().allocationRank());
        assertTrue(answer.content().text().contains("store(parcel, carrier, depot"));
        List<RepositoryEvidence> delivered = selected.stream()
                .filter(item -> item.content() != null && item.content().text() != null).toList();
        assertEquals(contentPolicy.getMaxEnrichedFiles(), delivered.size());
        assertTrue(delivered.stream().mapToInt(item -> item.content().text().length()).sum()
                <= contentPolicy.getMaxTotalCharacters());
        assertTrue(selected.stream().mapToInt(RepositoryEvidence::estimatedTokens).sum() <= 12_000);
    }

    @Test
    void aNamedFileKeepsItsPriorityAndItsOwnRelevance() {
        String named = ROOT + "InvoiceParcel.java";
        contentPolicy.setMaxEnrichedFiles(1);
        // The directory also brings in the better match, but the only place goes to the named file.
        List<RepositoryEvidence> selected = deliver(QUESTION, List.of("module", named));

        assertNotNull(find(selected, named).content().text());
        assertEquals(0, find(selected, named).questionDiscoveryScore());
        assertTrue(find(selected, ANSWER).questionDiscoveryScore() > 0);
        assertNull(find(selected, ANSWER).content().text());
    }

    @Test
    void withoutAQuestionNoDiscoveryScoreIsPublished() {
        assertTrue(collector.collect(request(null, List.of())).stream()
                .noneMatch(item -> item.extractionMetadata().containsKey("questionDiscovery")));
    }

    private List<RepositoryEvidence> deliver(String question, List<String> files) {
        ContextRequest request = request(question, files);
        var ranked = new DeterministicEvidenceRanker(new RetrievalFusionService(1, 1))
                .rank(collector.collect(request), request);
        var selection = new BudgetedDiverseEvidenceSelector().select(ranked, request);
        return enricher.enrich(request, selection).selection().selected();
    }

    private RepositoryEvidence find(List<RepositoryEvidence> evidence, String path) {
        return evidence.stream().filter(item -> path.equals(item.provenance().originatingFile()))
                .findFirst().orElse(null);
    }

    private ContextRequest request(String question, List<String> files) {
        AnalysisContext analysis = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "Fixture", "fixture", null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(), AnalysisType.STORY_CONTEXT_ANALYSIS,
                        "fixture", "v1", AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of());
        IntentDefinition intent = new IntentDefinition("fixture-intent", "v1", "Prepare verification",
                List.of(), List.of(), Map.of(), "fixture-prompt", List.of("engineering-story-v1"));
        return new ContextRequest(analysis, intent,
                new UserGuidance("Inspect", null, null, null, null, files), List.of(),
                new DeterministicContextIntelligence().plan(analysis, intent),
                new RepositoryContext.ContextBudget(60, 500, 20, 12_000),
                new RepositoryRevisionScope(projectId, sourceId, REVISION, workspace,
                        RepositoryRevisionScope.SOURCE_REQUESTED), question);
    }

    private void write(String relative, String text) throws IOException {
        Path path = workspace.resolve(relative);
        Files.createDirectories(path.getParent());
        Files.writeString(path, text);
    }

    @Test
    void anAccentedQuestionDeliversTheFileUsingItsWordsAndNotAFragment() throws IOException {
        String fragment = ROOT + "CommitDiff.java";
        String accented = ROOT + "Yankee.java";
        write(fragment, "class CommitDiff {\n    int diff;\n}\n");
        write(accented, "class Yankee {\n    // Le relevé diffère : dépôt, pièce, étape, contrôle, clôture.\n    int kept;\n}\n");
        String question = "Quel relevé diffère selon dépôt, pièce, étape, contrôle et clôture ?";

        for (Normalizer.Form form : List.of(Normalizer.Form.NFC, Normalizer.Form.NFD)) {
            List<RepositoryEvidence> selected = deliver(Normalizer.normalize(question, form), List.of());

            assertEquals(1, find(selected, accented).content().allocationRank());
            assertTrue(find(selected, accented).content().text().contains("Le relevé diffère"));
            assertEquals(56, find(selected, accented).questionDiscoveryScore());
            RepositoryEvidence other = find(selected, fragment);
            assertEquals(0, other == null ? 0 : other.questionDiscoveryScore());
        }
    }
}
