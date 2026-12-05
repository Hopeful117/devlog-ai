package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.AdrDocumentDiscoveryIndex;
import com.hopeful117.devlogai.repositorycontext.AdrStatusParser;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.DocumentBudgetPolicy;
import com.hopeful117.devlogai.repositorycontext.DocumentPriorityComparator;
import com.hopeful117.devlogai.repositorycontext.DocumentReferenceExtractor;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.collector.DocumentBodyCollector;
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.repositorycontext.selection.BudgetedDiverseEvidenceSelector;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.story.repository.EngineeringStoryRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mockito;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class EvidenceDeliveryBudgetCoordinationIntegrationTest {
    private static final String REVISION = "budget-coordination-revision";
    private static final String TARGET = "src/main/java/Target.java";
    private static final String QUESTION = "Which exact branch handles callback authorization?";

    @TempDir Path temp;

    @Test
    void collectorBodiesDoNotConsumeAllCharacterCapacityBeforeTargetedPassageLookup()
            throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Path root = temp.resolve("repository");
        Path decisions = root.resolve("docs/decisions");
        Files.createDirectories(decisions);
        Files.createDirectories(root.resolve("docs/stories/0001"));
        Files.createDirectories(root.resolve("src/main/java"));

        String storyText = "# Story 1\n\nSee ADR-067, ADR-063, ADR-085, and ADR-080.";
        Files.writeString(root.resolve("docs/stories/0001/story.md"), storyText);
        String adrText = "# ADR\n\n## Context\n\n" + "general complementary evidence ".repeat(190);
        for (String id : List.of("067", "063", "085", "080")) {
            Files.writeString(decisions.resolve("ADR-" + id + ".md"),
                    adrText + ("\n\n## Decision\n\n" + ("067".equals(id)
                            ? "Callback authorization evidence."
                            : "Independent complementary decision evidence.")));
        }
        String targetText = """
                package target;
                final class Target {
                    void authorizeCallback() {
                        if (!callbackAuthorization.isValid()) {
                            throw new SecurityException("callback authorization rejected");
                        }
                    }
                }
                """;
        Files.writeString(root.resolve(TARGET), targetText);

        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
        SynchronizedWorkspace workspace = new SynchronizedWorkspace(sourceId, root, REVISION);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findById(sourceId)).thenReturn(Optional.of(source));
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, REVISION)).thenReturn(workspace);

        SecureRepositoryContentReader reader = Mockito.spy(
                new SecureRepositoryContentReader(new CollectorLimits()));
        DocumentBudgetPolicy documentBudget = new DocumentBudgetPolicy(5, 5_300, 25_000);
        DocumentReferenceExtractor references = mock(DocumentReferenceExtractor.class);
        when(references.extract(anyString())).thenReturn(
                new DocumentReferenceExtractor.ExtractedReferences(
                        Set.of("67", "63", "85", "80"), Set.of(), Set.of(), false));
        DocumentBodyCollector collector = new DocumentBodyCollector(
                reader, sources, workspaces, mock(EngineeringStoryRepository.class),
                references, new AdrStatusParser(), documentBudget,
                new DocumentPriorityComparator(), new EvidenceFactory(), null,
                new AdrDocumentDiscoveryIndex(reader));

        EvidenceScore score = new EvidenceScore("fixture", Map.of(), Map.of(), 100,
                List.of(), new EvidenceScore.MatchStrength(100, 100));
        RepositoryEvidence target = new RepositoryEvidence(
                RepositoryContextLayer.RELATED_SOURCE_CODE, "CONFIG_FILE",
                "file:" + TARGET + "@" + REVISION, TARGET, Instant.EPOCH, score,
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                        "REPOSITORY", sourceId.toString(), TARGET, TARGET),
                Map.of("resolvedRevision", REVISION), 20, List.of("TARGET_FIXTURE"));

        EvidencePrecisionPolicy precision = new EvidencePrecisionPolicy(
                "budget-coordination", "v1", 30, 0, 100, 100, 101);
        ContextPlan plan = new ContextPlan("v1",
                List.of(new ContextProfileDefinition("budget-coordination",
                        ContextProfile.ENGINEERING_STORY, "v1", Map.of(), List.of(), 0,
                        100, precision)), Map.of(), List.of(), 0, precision, List.of());
        AnalysisContext analysis = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "Project", "project", null,
                        ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(),
                        AnalysisType.STORY_CONTEXT_ANALYSIS, "Story 1", "v1",
                        AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of());
        IntentDefinition intent = new IntentDefinition("engineering-story-context-analysis",
                "v1", "Investigate callback authorization", List.of(), List.of(), Map.of(), "v1");
        ContextRequest request = new ContextRequest(analysis, intent,
                new UserGuidance(QUESTION, null, null, null, null, List.of(TARGET)),
                List.of(), plan, new RepositoryContext.ContextBudget(60, 500, 20, 12_000),
                new RepositoryRevisionScope(projectId, sourceId, REVISION, root, "TEST"),
                QUESTION);

        List<RepositoryEvidence> candidates = new ArrayList<>(collector.collect(request));
        candidates.add(target);
        var selection = new BudgetedDiverseEvidenceSelector().select(candidates, request);
        RepositoryContentPolicy selectedContentBudget = new RepositoryContentPolicy();
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                selectedContentBudget, new SelectedContentAllocationPolicy(), reader,
                sources, workspaces);

        var result = enricher.enrich(request, selection);

        RepositoryEvidence deliveredTarget = result.selection().selected().stream()
                .filter(item -> TARGET.equals(item.provenance().originatingFile()))
                .findFirst().orElseThrow();
        assertTrue(deliveredTarget.content() != null
                        && deliveredTarget.content().passage() != null
                        && "PASSAGE_ADMITTED".equals(deliveredTarget.content().passage().state()),
                "targeted passage must remain available after document collection");
        assertTrue(result.selection().usedTokens() <= request.budget().maximumTokens());
        int retainedCharacters = result.selection().selected().stream()
                .map(RepositoryEvidence::content)
                .filter(java.util.Objects::nonNull)
                .map(com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent::text)
                .filter(java.util.Objects::nonNull)
                .mapToInt(String::length).sum();
        assertTrue(retainedCharacters <= selectedContentBudget.getMaxTotalCharacters(),
                () -> "admitted passages and retained complementary bodies share the character ceiling; "
                        + retainedCharacters + " chars: "
                        + result.selection().selected().stream().map(item ->
                        item.provenance().originatingFile() + "="
                                + (item.content() == null || item.content().text() == null ? 0
                                : item.content().text().length()) + "/"
                                + (item.content() == null || item.content().passage() == null ? "generic"
                                : item.content().passage().state())).toList());
        assertTrue(result.warnings().contains("CONTENT_REALLOCATION_FOR_PASSAGE_BUDGET"));
        RepositoryEvidence retainedAdr = result.selection().selected().stream()
                .filter(item -> item.kind().equals("ADR_DOCUMENT"))
                .filter(item -> item.content() != null && item.content().text() != null
                        && item.content().allocationReasons()
                                .contains("PASSAGE_RESERVE_REALLOCATION"))
                .findFirst().orElseThrow();
        assertTrue(retainedAdr.content().text().contains("## Context"));
        assertTrue(result.warnings().stream()
                .anyMatch(value -> value.startsWith("PASSAGE_CHARACTER_BUDGET_USED_RESERVED=")));
        assertTrue(result.warnings().stream()
                .anyMatch(value -> value.startsWith("PASSAGE_CHARACTER_BUDGET_RELEASED=")));
        assertEquals(result.selection().selected().stream()
                        .mapToInt(RepositoryEvidence::estimatedTokens).sum(),
                result.selection().usedTokens(), "selected content must be accounted exactly once");
        Mockito.verify(reader).readComplete(workspace, TARGET, Integer.MAX_VALUE);
        verify(workspaces, times(2)).synchronize(source, REVISION);
    }
}
