package com.hopeful117.devlogai.repositorycontext.selection;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.enrichment.RepositoryContentPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedContentAllocationPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AdaptiveEvidenceSelectionTest {
    @TempDir
    Path workspacePath;

    private static final EvidencePrecisionPolicy POLICY =
            new EvidencePrecisionPolicy("adaptive-fixture", "v1",
                    50, 35, 25, 20, 75);

    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();
    private final BudgetedDiverseEvidenceSelector selector =
            new BudgetedDiverseEvidenceSelector();

    @Test
    void technicalQuestionAdmitsRelevantDirectFilesBeforeHistoricalSummariesFillBudget() {
        List<RepositoryEvidence> candidates = representativeCandidates();

        // The existing history-first policy reproduces the observed failure mode:
        // high-ranking history fills the 60-item budget before direct files.
        var before = selector.select(candidates,
                request(List.of(RepositoryContextLayer.GIT_HISTORY,
                        RepositoryContextLayer.COMMIT_DIFF,
                        RepositoryContextLayer.RELATED_SOURCE_CODE)));
        assertEquals(60, before.selected().size());
        assertEquals(0, directFileCount(before.selected()));

        var after = selector.select(candidates,
                request(List.of(RepositoryContextLayer.RELATED_SOURCE_CODE,
                        RepositoryContextLayer.GIT_HISTORY,
                        RepositoryContextLayer.COMMIT_DIFF)));

        assertEquals(60, after.selected().size());
        assertEquals(12, after.selected().stream().filter(value ->
                value.kind().equals("SOURCE_FILE")).count());
        assertEquals(12, after.selected().stream().filter(value ->
                value.kind().equals("TEST_FILE")).count());
        assertTrue(after.selected().stream().filter(value ->
                value.kind().equals("SOURCE_FILE") || value.kind().equals("TEST_FILE"))
                .allMatch(value -> value.relevanceScore() >= POLICY.minimumRelevanceScore()));
        assertTrue(after.selected().stream().filter(value ->
                value.kind().equals("SOURCE_FILE") || value.kind().equals("TEST_FILE"))
                .allMatch(value -> after.decisions().stream().anyMatch(decision ->
                        decision.evidenceReference().equals(value.reference())
                                && (decision.reason().equals(
                                "SELECTED_BY_RELEVANT_TECHNICAL_EVIDENCE")
                                || decision.reason().equals("SELECTED_BY_DIVERSITY")))));
        assertTrue(after.usedTokens() <= 12_000);
        assertTrue(after.selected().stream().anyMatch(value ->
                value.kind().equals("INSIGHT") || value.kind().equals("DECISION")));
        assertEquals(after.selected().stream().map(RepositoryEvidence::reference).toList(),
                selector.select(candidates, request(List.of(
                        RepositoryContextLayer.RELATED_SOURCE_CODE,
                        RepositoryContextLayer.GIT_HISTORY,
                        RepositoryContextLayer.COMMIT_DIFF))).selected().stream()
                        .map(RepositoryEvidence::reference).toList());
    }

    @Test
    void selectedTechnicalFilesAreReadAtPinnedRevisionWithinExistingEnrichmentBudgets()
            throws IOException {
        List<RepositoryEvidence> candidates = representativeCandidates();
        var selected = selector.select(candidates,
                request(List.of(RepositoryContextLayer.RELATED_SOURCE_CODE,
                        RepositoryContextLayer.GIT_HISTORY,
                        RepositoryContextLayer.COMMIT_DIFF)));

        for (int index = 0; index < 14; index++) {
            Files.createDirectories(workspacePath.resolve("src/main/java"));
            Files.writeString(workspacePath.resolve("src/main/java/Source" + index + ".java"),
                    "class SelectionSource" + index + " {}");
        }
        for (int index = 0; index < 13; index++) {
            Files.createDirectories(workspacePath.resolve("src/test/java"));
            Files.writeString(workspacePath.resolve("src/test/java/Test" + index + "Test.java"),
                    "class SelectionTest" + index + " {}");
        }

        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "pinned-fixture-revision")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "pinned-fixture-revision"));

        RepositoryContentPolicy contentPolicy = new RepositoryContentPolicy();
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                contentPolicy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        AnalysisContext context = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "Fixture", "fixture",
                        null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(),
                        AnalysisType.ARCHITECTURE_REVIEW, "fixture", "v1",
                        AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of());
        ContextRequest enrichmentRequest = new ContextRequest(context, null, null,
                List.of(), null, new RepositoryContext.ContextBudget(60, 500, 20, 12_000));

        var enriched = enricher.enrich(enrichmentRequest, selected);

        assertTrue(enriched.selection().usedTokens() <= 12_000);
        assertTrue(enriched.selection().selected().stream().filter(value ->
                value.kind().equals("SOURCE_FILE") || value.kind().equals("TEST_FILE"))
                .allMatch(value -> value.content() != null
                        && (value.content().text() == null
                        || value.content().revision().equals("pinned-fixture-revision"))));
        assertTrue(enriched.selection().selected().stream().anyMatch(value ->
                value.kind().equals("SOURCE_FILE")
                        && value.content().text() != null
                        && value.content().text().contains("SelectionSource")));
        assertTrue(enriched.selection().selected().stream().anyMatch(value ->
                value.kind().equals("TEST_FILE")
                        && value.content().text() != null
                        && value.content().text().contains("SelectionTest")));
        assertTrue(enriched.selection().selected().stream().filter(value ->
                (value.kind().equals("SOURCE_FILE") || value.kind().equals("TEST_FILE"))
                        && value.content().text() != null).count() <= 6);
    }

    @Test
    void historicalQuestionRetainsHistoryAndDoesNotRunTechnicalAdmissionPass() {
        var result = selector.select(representativeCandidates(),
                request(List.of(RepositoryContextLayer.GIT_HISTORY,
                        RepositoryContextLayer.COMMIT_DIFF,
                        RepositoryContextLayer.RELATED_SOURCE_CODE)));

        assertTrue(result.selected().stream().filter(value ->
                value.kind().equals("COMMIT_DIFF") || value.kind().equals("GIT_HISTORY"))
                .count() >= 20);
        assertEquals(0, directFileCount(result.selected()));
        assertEquals(0, result.selected().stream().filter(value ->
                value.kind().equals("SOURCE_FILE") || value.kind().equals("TEST_FILE"))
                .filter(value -> result.decisions().stream().anyMatch(decision ->
                        decision.evidenceReference().equals(value.reference())
                                && decision.reason().equals(
                                "SELECTED_BY_RELEVANT_TECHNICAL_EVIDENCE"))).count());
    }

    @Test
    void technicalProfileDoesNotForceFilesBelowExistingRelevanceThreshold() {
        List<RepositoryEvidence> candidates = new ArrayList<>();
        candidates.add(evidence("irrelevant-source", "SOURCE_FILE", 20));
        candidates.add(evidence("irrelevant-test", "TEST_FILE", 30));
        for (int index = 0; index < 20; index++)
            candidates.add(evidence("commit-" + index, "COMMIT_DIFF", 90 - index));

        var result = selector.select(candidates,
                request(List.of(RepositoryContextLayer.RELATED_SOURCE_CODE,
                        RepositoryContextLayer.COMMIT_DIFF)));

        assertEquals(0, directFileCount(result.selected()));
        assertTrue(result.decisions().stream().filter(value ->
                value.evidenceReference().startsWith("irrelevant-"))
                .allMatch(value -> value.reason().equals("INSUFFICIENT_RELEVANCE")
                        || value.reason().equals("CATEGORY_CONCENTRATION_LIMIT")));
    }

    private List<RepositoryEvidence> representativeCandidates() {
        List<RepositoryEvidence> values = new ArrayList<>();
        for (int index = 0; index < 20; index++) {
            values.add(evidence("commit-diff-" + index, "COMMIT_DIFF", 90 - index));
            values.add(evidence("git-history-" + index, "GIT_HISTORY", 88 - index));
            values.add(evidence("insight-" + index, "INSIGHT", 72 - index));
            values.add(evidence("decision-" + index, "DECISION", 70 - index));
            values.add(evidence("story-" + index, "ENGINEERING_STORY", 68 - index));
            values.add(evidence("roadmap-" + index, "MILESTONE", 66 - index));
        }
        for (int index = 0; index < 14; index++)
            values.add(evidence("source-" + index, "SOURCE_FILE",
                    index < 3 ? 60 : 49 - index / 4));
        for (int index = 0; index < 13; index++)
            values.add(evidence("test-" + index, "TEST_FILE",
                    index < 3 ? 61 : 48 - index / 4));
        return values;
    }

    private long directFileCount(List<RepositoryEvidence> selected) {
        return selected.stream().filter(value -> value.kind().equals("SOURCE_FILE")
                || value.kind().equals("TEST_FILE")).count();
    }

    private ContextRequest request(List<RepositoryContextLayer> preferredLayers) {
        var profile = new ContextProfileDefinition("fixture-profile",
                ContextProfile.ENGINEERING_STORY, "v1", Map.of(),
                preferredLayers, 1, 100, POLICY);
        var plan = new ContextPlan("fixture-plan", List.of(profile), Map.of(),
                preferredLayers, 1, POLICY, List.of());
        return new ContextRequest(mock(
                com.hopeful117.devlogai.analysis.context.AnalysisContext.class),
                mock(com.hopeful117.devlogai.intent.model.IntentDefinition.class),
                null, List.of(), plan,
                new RepositoryContext.ContextBudget(60, 500, 20, 12_000));
    }

    private RepositoryEvidence evidence(String reference, String kind, int score) {
        RepositoryContextLayer layer = switch (kind) {
            case "COMMIT_DIFF" -> RepositoryContextLayer.COMMIT_DIFF;
            case "GIT_HISTORY" -> RepositoryContextLayer.GIT_HISTORY;
            case "DECISION" -> RepositoryContextLayer.ADR;
            case "INSIGHT" -> RepositoryContextLayer.VALIDATED_INSIGHT;
            case "ENGINEERING_STORY", "MILESTONE" -> RepositoryContextLayer.ROADMAP;
            default -> RepositoryContextLayer.RELATED_SOURCE_CODE;
        };
        String file = kind.equals("SOURCE_FILE")
                ? "src/main/java/Source" + reference.substring("source-".length()) + ".java"
                : kind.equals("TEST_FILE")
                ? "src/test/java/Test" + reference.substring("test-".length()) + "Test.java"
                : reference;
        String evidenceReference = kind.equals("SOURCE_FILE") || kind.equals("TEST_FILE")
                ? "file:" + file : reference;
        return new RepositoryEvidence(layer, kind, evidenceReference, reference, Instant.EPOCH,
                new EvidenceScore("fixture", Map.of(), Map.of(), score, List.of()),
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                "DETERMINISTIC_EXTRACTION",
                kind.equals("SOURCE_FILE") || kind.equals("TEST_FILE")
                        ? sourceId.toString() : "repository",
                kind.equals("SOURCE_FILE") || kind.equals("TEST_FILE") ? file : reference,
                reference),
                Map.of("resolvedRevision", "pinned-fixture-revision"),
                10, List.of("FIXTURE"));
    }
}
