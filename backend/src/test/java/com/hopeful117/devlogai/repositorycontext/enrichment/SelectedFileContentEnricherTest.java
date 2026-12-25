package com.hopeful117.devlogai.repositorycontext.enrichment;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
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
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class SelectedFileContentEnricherTest {
    @TempDir
    Path workspacePath;

    @Test
    void enrichesOnlySourceAndTestWithinAllBudgets() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src/main/java"));
        Files.createDirectories(workspacePath.resolve("src/test/java"));
        Files.writeString(workspacePath.resolve("src/main/java/App.java"),
                "public class Application {}");
        Files.writeString(workspacePath.resolve("src/test/java/AppTest.java"),
                "class ApplicationTest {}");
        Files.writeString(workspacePath.resolve("pom.xml"), "<secret>never</secret>");

        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxEnrichedFiles(2);
        policy.setMaxCharactersPerFile(8);
        policy.setMaxTotalCharacters(12);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        List<RepositoryEvidence> selected = List.of(
                evidence(sourceId, "SOURCE_FILE", "src/main/java/App.java"),
                evidence(sourceId, "TEST_FILE", "src/test/java/AppTest.java"),
                evidence(sourceId, "CONFIG_FILE", "pom.xml"));

        var result = enricher.enrich(request(projectId, 1000), selection(selected));

        RepositoryEvidence sourceEvidence = result.selection().selected().get(0);
        RepositoryEvidence testEvidence = result.selection().selected().get(1);
        RepositoryEvidence configEvidence = result.selection().selected().get(2);
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED,
                sourceEvidence.content().status());
        assertEquals(8, sourceEvidence.content().text().length());
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED,
                testEvidence.content().status());
        assertEquals(4, testEvidence.content().text().length());
        assertNull(configEvidence.content());
        assertTrue(result.selection().usedTokens() <= 1000);
        assertEquals(result.selection().selected().stream()
                        .mapToInt(RepositoryEvidence::estimatedTokens).sum(),
                result.selection().usedTokens());
        assertTrue(result.warnings().contains("CONTENT_ENRICHMENT_TRUNCATED"));
        verify(workspaces).synchronize(source, "abc123");
    }

    @Test
    void enrichesARequestedNonSourceFileWithoutObjectiveMention() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("docs/decisions"));
        Files.writeString(workspacePath.resolve("docs/decisions/ADR-001.md"), "# ADR 1 decision");
        Files.writeString(workspacePath.resolve("pom.xml"), "<project/>");
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)).thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()), sources, workspaces);
        ContextRequest base = request(projectId, 1000);
        ContextRequest request = new ContextRequest(base.analysisContext(), base.intent(),
                new com.hopeful117.devlogai.intent.model.UserGuidance(
                        "Inspect", null, null, null, null, List.of("docs/decisions")),
                List.of(), base.contextPlan(), base.budget(), null);

        var result = enricher.enrich(request, selection(List.of(
                evidence(sourceId, "CONFIG_FILE", "docs/decisions/ADR-001.md"),
                evidence(sourceId, "CONFIG_FILE", "pom.xml"))));

        // Story 0243: the requested document is enriched; an unrequested config file is not.
        RepositoryEvidence requested = result.selection().selected().get(0);
        assertEquals(RepositoryEvidenceContent.Status.COMPLETE, requested.content().status());
        assertEquals("# ADR 1 decision", requested.content().text());
        assertNull(result.selection().selected().get(1).content());
    }

    @Test
    void preservesPathEvidenceWhenWorkspaceIsUnavailable() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.empty());
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        RepositoryEvidence original = evidence(
                sourceId, "SOURCE_FILE", "src/main/java/App.java");

        var result = enricher.enrich(request(projectId, 1000),
                selection(List.of(original)));

        RepositoryEvidence returned = result.selection().selected().getFirst();
        assertEquals(original.reference(), returned.reference());
        assertEquals(original.summary(), returned.summary());
        assertEquals(RepositoryEvidenceContent.Status.UNAVAILABLE,
                returned.content().status());
        assertEquals("WORKSPACE_UNAVAILABLE", returned.content().reason());
    }

    @Test
    void concurrentSamePathReadsRemainPinnedToTheirOwnRevisions() throws Exception {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String path = "src/main/java/CallbackService.java";
        String revisionA = "revision-a";
        String revisionB = "revision-b";
        Path workspaceA = workspacePath.resolve("revision-a");
        Path workspaceB = workspacePath.resolve("revision-b");
        Files.createDirectories(workspaceA.resolve("src/main/java"));
        Files.createDirectories(workspaceB.resolve("src/main/java"));
        Files.writeString(workspaceA.resolve(path),
                "callback snapshot persistence belongs to revision A\n");
        Files.writeString(workspaceB.resolve(path),
                "callback snapshot validation belongs to revision B\n");

        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revisionA)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspaceA, revisionA));
        when(workspaces.synchronize(source, revisionB)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspaceB, revisionB));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()), sources, workspaces);

        var resultA = CompletableFuture.supplyAsync(() -> enrichAtRevision(
                enricher, projectId, sourceId, path, revisionA, workspaceA));
        var resultB = CompletableFuture.supplyAsync(() -> enrichAtRevision(
                enricher, projectId, sourceId, path, revisionB, workspaceB));
        RepositoryEvidence evidenceA = resultA.join();
        RepositoryEvidence evidenceB = resultB.join();

        assertTrue(evidenceA.content().text().contains("revision A"));
        assertFalse(evidenceA.content().text().contains("revision B"));
        assertTrue(evidenceB.content().text().contains("revision B"));
        assertFalse(evidenceB.content().text().contains("revision A"));
        assertEquals(revisionA, evidenceA.content().passage().revision());
        assertEquals(revisionB, evidenceB.content().passage().revision());
        assertEquals(1, evidenceA.content().passage().startLine());
        assertEquals(2, evidenceA.content().passage().endLine());
        assertEquals(1, evidenceB.content().passage().startLine());
        assertEquals(2, evidenceB.content().passage().endLine());
        assertEquals(path, evidenceA.provenance().originatingFile());
        assertEquals(path, evidenceB.provenance().originatingFile());
    }

    private RepositoryEvidence enrichAtRevision(
            SelectedFileContentEnricher enricher, UUID projectId, UUID sourceId,
            String path, String revision, Path workspace) {
        RepositoryEvidence base = evidence(sourceId, "SOURCE_FILE", path);
        RepositoryEvidence item = new RepositoryEvidence(base.layer(), base.kind(),
                "file:" + path + "@" + revision, base.summary(), base.occurredAt(),
                base.score(), base.relatedReferences(), base.provenance(),
                Map.of("collectorId", "test", "resolvedRevision", revision),
                base.estimatedTokens(), base.rankingReasons());
        ContextRequest baseRequest = request(projectId, 1000);
        ContextRequest request = new ContextRequest(baseRequest.analysisContext(),
                baseRequest.intent(), baseRequest.guidance(), baseRequest.validatedInsights(),
                baseRequest.contextPlan(), baseRequest.budget(),
                new RepositoryRevisionScope(projectId, sourceId, revision,
                        workspace, RepositoryRevisionScope.SOURCE_REQUESTED),
                "callback snapshot");
        return enricher.enrich(request, selection(List.of(item)))
                .selection().selected().getFirst();
    }

    @Test
    void localizesQuestionRelevantPassageAndCarriesPinnedInclusiveRange() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "abc123";
        String path = "src/main/java/CallbackService.java";
        Files.createDirectories(workspacePath.resolve("src/main/java"));
        Files.writeString(workspacePath.resolve(path), """
                unrelated opening
                unrelated second
                callback persistence contract
                validate callback identity before save
                persist the accepted snapshot
                preserve terminal callback digest
                return the stored result
                unrelated ending
                """);
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, revision));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        ContextRequest base = request(projectId, 1000);
        ContextRequest question = new ContextRequest(base.analysisContext(),
                base.intent(), base.guidance(), base.validatedInsights(),
                base.contextPlan(), base.budget(),
                new RepositoryRevisionScope(projectId, sourceId, revision,
                        workspacePath, RepositoryRevisionScope.SOURCE_REQUESTED),
                "callback persistence accepted snapshot terminal digest");

        var result = enricher.enrich(question, selection(List.of(
                evidence(sourceId, "SOURCE_FILE", path))));
        RepositoryEvidence localized = result.selection().selected().getFirst();

        assertTrue(localized.content().text().contains("persist the accepted snapshot"));
        assertEquals(revision, localized.content().passage().revision());
        assertEquals("PASSAGE_ADMITTED", localized.content().passage().state());
        assertTrue(localized.content().passage().startLine() <= 3);
        assertTrue(localized.content().passage().endLine() >= 6);
    }

    @Test
    void marksAdditionalEligibleEvidenceWhenFileLimitIsReached() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src/main/java"));
        Files.writeString(workspacePath.resolve("src/main/java/App.java"), "class App {}");
        Files.writeString(workspacePath.resolve("src/main/java/Other.java"), "class Other {}");
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxEnrichedFiles(1);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);

        var result = enricher.enrich(request(projectId, 1000), selection(List.of(
                evidence(sourceId, "SOURCE_FILE", "src/main/java/App.java"),
                evidence(sourceId, "SOURCE_FILE", "src/main/java/Other.java"))));

        assertEquals(RepositoryEvidenceContent.Status.COMPLETE,
                result.selection().selected().get(0).content().status());
        assertEquals(RepositoryEvidenceContent.Status.SKIPPED,
                result.selection().selected().get(1).content().status());
        assertEquals("ENRICHED_FILE_LIMIT",
                result.selection().selected().get(1).content().reason());
        assertTrue(result.warnings().contains("CONTENT_ENRICHMENT_LIMIT_APPLIED"));
    }

    @Test
    void enrichesStrongerEqualScoreMatchBeforeAlphabeticalDistractor()
            throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src/aaa"));
        Files.createDirectories(workspacePath.resolve("src/zzz"));
        Files.writeString(workspacePath.resolve("src/aaa/Distractor.java"),
                "class Distractor {}");
        Files.writeString(workspacePath.resolve("src/zzz/Central.java"),
                "class Central {}");
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxEnrichedFiles(1);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);

        var result = enricher.enrich(request(projectId, 1000), selection(List.of(
                evidence(sourceId, "SOURCE_FILE", "src/aaa/Distractor.java",
                        49, 100),
                evidence(sourceId, "SOURCE_FILE", "src/zzz/Central.java",
                        49, 200))));

        RepositoryEvidence distractor = result.selection().selected().get(0);
        RepositoryEvidence central = result.selection().selected().get(1);
        assertEquals(RepositoryEvidenceContent.Status.SKIPPED,
                distractor.content().status());
        assertEquals("ENRICHED_FILE_LIMIT", distractor.content().reason());
        assertEquals(RepositoryEvidenceContent.Status.COMPLETE,
                central.content().status());
        assertEquals("class Central {}", central.content().text());
        assertEquals(1, central.content().allocationRank());
        assertTrue(central.content().allocationReasons().contains(
                "SEMANTIC_MATCH_STRENGTH=200"));
    }

    @Test
    void reservesRemainingTokenBudgetForEveryAvailableContentSlot()
            throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        Files.writeString(workspacePath.resolve("src/First.java"), "x".repeat(4000));
        Files.writeString(workspacePath.resolve("src/Second.java"), "y".repeat(4000));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxEnrichedFiles(2);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        List<RepositoryEvidence> selected = List.of(
                evidence(sourceId, "SOURCE_FILE", "src/First.java", 49, 200),
                evidence(sourceId, "SOURCE_FILE", "src/Second.java", 49, 100));
        int initialTokens = selection(selected).usedTokens();

        var result = enricher.enrich(request(projectId, initialTokens + 300),
                selection(selected));

        RepositoryEvidence first = result.selection().selected().get(0);
        RepositoryEvidence second = result.selection().selected().get(1);
        assertTrue(!first.content().text().isEmpty());
        assertTrue(!second.content().text().isEmpty());
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED,
                first.content().status());
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED,
                second.content().status());
        assertTrue(result.selection().usedTokens() <= initialTokens + 300);
        assertTrue(!result.warnings().contains(
                "CONTENT_ALLOCATION_METADATA_BUDGET_EXHAUSTED"));
    }

    @Test
    void truncatesRelevantFileAtConfiguredPerFileLimitEvenWhenTokenBudgetHasRoom()
            throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        String sentinel = "ANSWER_CRITICAL_CALLBACK_PERSISTENCE_BODY";
        Files.writeString(workspacePath.resolve("src/Flow.java"),
                "x".repeat(4_500) + "\n" + sentinel);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = source(projectId, sourceId);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        RepositoryEvidence selected = evidence(sourceId, "SOURCE_FILE", "src/Flow.java");

        var result = enricher.enrich(request(projectId, 20_000),
                selection(List.of(selected)));

        RepositoryEvidence returned = result.selection().selected().getFirst();
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED,
                returned.content().status());
        assertEquals(4_000, returned.content().text().length());
        assertTrue(!returned.content().text().contains(sentinel));
        assertTrue(result.selection().usedTokens() < 20_000);
    }

    @Test
    void questionAwareAllocationPrefersComplementaryFixtureEvidenceWithinTheSameBudget()
            throws IOException {
        UUID sourceId = UUID.randomUUID();
        UUID projectId = UUID.randomUUID();
        String revision = "pinned-fixture-revision";
        Map<String, String> fixtureContents = Map.of(
                "src/test/java/EngineeringStoryContext/DevlogResourceUriFactoryTest.java",
                "URI_TEST",
                "src/test/java/EngineeringStoryContext/EngineeringStoryContextControllerWebMvcTest.java",
                "LEGACY_CONTEXT_TEST",
                "src/main/java/StoryContextInvestigationActionService.java",
                "INVESTIGATION_SERVICE",
                "src/main/java/StoryContextInvestigationActionController.java",
                "INVESTIGATION_ENDPOINT",
                "src/main/java/InvestigationActionRequest.java",
                "ACTION_CONTRACT",
                "src/test/java/InvestigationActionFlowIntegrationTest.java",
                "RELEVANT_INTEGRATION_TEST");
        for (Map.Entry<String, String> entry : fixtureContents.entrySet()) {
            Path file = workspacePath.resolve(entry.getKey());
            Files.createDirectories(file.getParent());
            Files.writeString(file, entry.getValue()
                    + "x".repeat(4_000 - entry.getValue().length()));
        }

        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, revision));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);

        List<RepositoryEvidence> selected = List.of(
                scoredEvidence(sourceId, "TEST_FILE",
                        "src/test/java/EngineeringStoryContext/DevlogResourceUriFactoryTest.java",
                        "EngineeringStoryContext DevlogResourceUriFactoryTest", 90),
                scoredEvidence(sourceId, "TEST_FILE",
                        "src/test/java/EngineeringStoryContext/EngineeringStoryContextControllerWebMvcTest.java",
                        "EngineeringStoryContextControllerWebMvcTest", 90),
                scoredEvidence(sourceId, "SOURCE_FILE",
                        "src/main/java/StoryContextInvestigationActionService.java",
                        "StoryContextInvestigationActionService orchestration", 65),
                scoredEvidence(sourceId, "SOURCE_FILE",
                        "src/main/java/StoryContextInvestigationActionController.java",
                        "StoryContextInvestigationActionController endpoint", 62),
                scoredEvidence(sourceId, "SOURCE_FILE",
                        "src/main/java/InvestigationActionRequest.java",
                        "InvestigationActionRequest request", 60),
                scoredEvidence(sourceId, "TEST_FILE",
                        "src/test/java/InvestigationActionFlowIntegrationTest.java",
                        "InvestigationActionFlowIntegrationTest integration", 58));

        // Fixture baseline: the previous comparator had no query/coverage input.
        var before = enricher.enrich(request(projectId, 12_000),
                selection(selected));
        var after = enricher.enrich(questionRequest(projectId, sourceId, revision),
                selection(selected));

        List<RepositoryEvidence> beforeWithContent = before.selection().selected().stream()
                .filter(value -> value.content() != null && value.content().text() != null)
                .toList();
        List<RepositoryEvidence> afterWithContent = after.selection().selected().stream()
                .filter(value -> value.content() != null && value.content().text() != null)
                .toList();
        java.util.Comparator<RepositoryEvidence> allocationOrder =
                java.util.Comparator.comparingInt(value ->
                        value.content().allocationRank());
        assertEquals(List.of(
                        "src/test/java/EngineeringStoryContext/DevlogResourceUriFactoryTest.java",
                        "src/test/java/EngineeringStoryContext/EngineeringStoryContextControllerWebMvcTest.java",
                        "src/main/java/StoryContextInvestigationActionService.java"),
                beforeWithContent.stream().sorted(allocationOrder).map(value ->
                        value.provenance().originatingFile()).toList());
        assertEquals(List.of(
                        "src/main/java/StoryContextInvestigationActionService.java",
                        "src/main/java/StoryContextInvestigationActionController.java",
                        "src/main/java/InvestigationActionRequest.java"),
                afterWithContent.stream().sorted(allocationOrder).map(value ->
                        value.provenance().originatingFile()).toList());
        assertEquals(12_000, beforeWithContent.stream()
                .mapToInt(value -> value.content().text().length()).sum());
        assertEquals(12_000, afterWithContent.stream()
                .mapToInt(value -> value.content().text().length()).sum());
        assertTrue(afterWithContent.stream().allMatch(value ->
                revision.equals(value.content().revision())));
        assertEquals(selected.stream().map(RepositoryEvidence::reference).toList(),
                after.selection().selected().stream()
                        .map(RepositoryEvidence::reference).toList());
        assertTrue(after.selection().usedTokens() <= 12_000);
        verify(workspaces, org.mockito.Mockito.times(2)).synchronize(source, revision);
    }

    @Test
    void unusedPassageReservationReturnsToGenericSelectedContent() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        Files.writeString(workspacePath.resolve("src/Generic.java"),
                "ordinary selected context that does not match the question\n");
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxTotalCharacters(1_000);
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        RepositoryEvidence selected = evidence(sourceId, "SOURCE_FILE",
                "src/Generic.java");
        ContextRequest question = questionRequest(projectId, sourceId, "abc123",
                2_000, "unrelated callback invariant");

        var result = enricher.enrich(question, selection(List.of(selected)));

        RepositoryEvidence generic = result.selection().selected().getFirst();
        assertEquals(RepositoryEvidenceContent.Status.COMPLETE, generic.content().status());
        assertEquals("ordinary selected context that does not match the question\n",
                generic.content().text());
        assertNull(generic.content().passage());
        assertTrue(accountingValue(result.warnings(),
                "PASSAGE_BUDGET_RELEASED_TOKENS") > 0);
        assertTrue(result.selection().usedTokens() <= question.budget().maximumTokens());
    }

    @Test
    void smallPassageReleasesUnusedReserveToGenericSelectedContent()
            throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        Files.writeString(workspacePath.resolve("src/Callback.java"), """
                unrelated setup
                callback persistence contract
                preserve accepted snapshot before acknowledgement
                unrelated teardown
                """);
        Files.writeString(workspacePath.resolve("src/Context.java"),
                "generic context body with independent selected evidence\n");
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxTotalCharacters(1_000);
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        List<RepositoryEvidence> selected = List.of(
                evidence(sourceId, "SOURCE_FILE", "src/Callback.java", 100, 100),
                evidence(sourceId, "SOURCE_FILE", "src/Context.java", 40, 0));

        var result = enricher.enrich(questionRequest(projectId, sourceId, "abc123",
                2_000, "callback persistence accepted snapshot acknowledgement"),
                selection(selected));

        RepositoryEvidence passage = result.selection().selected().get(0);
        RepositoryEvidence fallback = result.selection().selected().get(1);
        assertEquals("PASSAGE_ADMITTED", passage.content().passage().state());
        assertEquals(RepositoryEvidenceContent.Status.COMPLETE,
                fallback.content().status());
        assertTrue(fallback.content().text().contains("generic context body"));
        assertNull(fallback.content().passage());
        assertTrue(accountingValue(result.warnings(),
                "PASSAGE_BUDGET_RELEASED_TOKENS") > 0);
        assertTrue(result.selection().usedTokens() <= 2_000);
    }

    @Test
    void passageCanBorrowGeneralCapacityAfterUsingTheTwentyFivePercentReserve()
            throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        String body = java.util.stream.IntStream.range(0, 20)
                .mapToObj(index -> "callback persistence accepted snapshot "
                        + index + " " + "x".repeat(150))
                .collect(java.util.stream.Collectors.joining("\n"));
        Files.writeString(workspacePath.resolve("src/Callback.java"), body);
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxTotalCharacters(4_000);
        policy.setMaxCharactersPerFile(4_000);
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        RepositoryEvidence selected = evidence(sourceId, "SOURCE_FILE",
                "src/Callback.java");
        ContextRequest question = questionRequest(projectId, sourceId, "abc123",
                2_000, "callback persistence accepted snapshot");
        int initialTokens = selection(List.of(selected)).usedTokens();

        var result = enricher.enrich(question, selection(List.of(selected)));
        int reservation = accountingValue(result.warnings(),
                "PASSAGE_BUDGET_AVAILABLE_TOKENS");
        int reservedUsed = accountingValue(result.warnings(),
                "PASSAGE_BUDGET_USED_RESERVED_TOKENS");
        int passageTokens = accountingValue(result.warnings(),
                "PASSAGE_BUDGET_PASSAGE_TOKENS");

        assertEquals("PASSAGE_ADMITTED",
                result.selection().selected().getFirst().content().passage().state());
        assertEquals(reservation, reservedUsed);
        assertTrue(passageTokens > reservation,
                "useful passage should borrow remaining general capacity");
        assertTrue(result.selection().usedTokens() <= question.budget().maximumTokens());
        assertTrue(result.selection().usedTokens() > initialTokens);
    }

    @Test
    void globalSaturationNeverExceedsTheExistingBudget() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        Files.createDirectories(workspacePath.resolve("src"));
        Files.writeString(workspacePath.resolve("src/Callback.java"),
                "callback persistence accepted snapshot");
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, "abc123")).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                new RepositoryContentPolicy(), new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        RepositoryEvidence selected = evidence(sourceId, "SOURCE_FILE",
                "src/Callback.java");
        int initialTokens = selection(List.of(selected)).usedTokens();

        var result = enricher.enrich(questionRequest(projectId, sourceId, "abc123",
                initialTokens + 1, "callback persistence accepted snapshot"),
                selection(List.of(selected)));

        assertTrue(result.selection().usedTokens() <= initialTokens + 1);
        RepositoryEvidence saturated = result.selection().selected().getFirst();
        assertTrue(saturated.content() == null || saturated.content().text() == null);
    }

    private int accountingValue(List<String> warnings, String key) {
        return warnings.stream().filter(value -> value.startsWith(key + "="))
                .map(value -> Integer.parseInt(value.substring(key.length() + 1)))
                .findFirst().orElseThrow(() -> new AssertionError("Missing " + key));
    }

    private Source source(UUID projectId, UUID sourceId) {
        return Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
    }

    @Test
    void exactTargetsHaveFirstOpportunityAndReportTheResourceThatStoppedDelivery() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "abc123";
        String first = "docs/first.md";
        String second = "docs/second.md";
        String generic = "docs/generic.md";
        String paragraph = "The fencing nonce is required before issuing a write lease,\n"
                + "except when the lease is read-only. " + "The caller keeps the original nonce. ".repeat(9);
        Files.createDirectories(workspacePath.resolve("docs"));
        Files.writeString(workspacePath.resolve(first), paragraph);
        Files.writeString(workspacePath.resolve(second), paragraph.replace("caller", "issuer"));
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, revision));
        var preload = evidence(sourceId, "ADR_DOCUMENT", generic, 100, 100)
                .withContent(new RepositoryEvidenceContent(RepositoryEvidenceContent.Status.COMPLETE,
                        "Optional generic body. ".repeat(20), null, "document", "v1", revision));
        var firstFile = evidence(sourceId, "CONFIG_FILE", first, 80, 80);
        var secondFile = evidence(sourceId, "CONFIG_FILE", second, 80, 80);
        var selected = selection(List.of(preload, secondFile, firstFile));
        String question = "When does the fencing nonce apply to a lease?";
        int bothDeliveredTokens = 0;
        for (String limit : List.of("FITS", "ENRICHED_FILE_LIMIT", "CONTENT_CHARACTER_LIMIT", "CONTENT_TOKEN_LIMIT")) {
            RepositoryContentPolicy policy = new RepositoryContentPolicy();
            policy.setMaxEnrichedFiles("ENRICHED_FILE_LIMIT".equals(limit) ? 1 : 2);
            policy.setMaxTotalCharacters("CONTENT_CHARACTER_LIMIT".equals(limit)
                    ? paragraph.length() + 16 : 12_000);
            int tokens = "CONTENT_TOKEN_LIMIT".equals(limit)
                    ? bothDeliveredTokens - paragraph.length() / 8 : 12_000;
            ContextRequest base = questionRequest(projectId, sourceId, revision, tokens, question);
            ContextRequest targeted = new ContextRequest(base.analysisContext(), base.intent(),
                    new UserGuidance(question, null, null, null, null, List.of("docs", second, first)),
                    base.validatedInsights(), base.contextPlan(), base.budget(), base.revisionScope(), question);
            var enricher = new SelectedFileContentEnricher(policy, new SelectedContentAllocationPolicy(),
                    new SecureRepositoryContentReader(new CollectorLimits()), sources, workspaces);

            var result = enricher.enrich(targeted, selected);
            var content = result.selection().selected().stream()
                    .filter(item -> !generic.equals(item.provenance().originatingFile()))
                    .collect(java.util.stream.Collectors.toMap(
                            item -> item.provenance().originatingFile(), RepositoryEvidence::content));
            assertEquals(paragraph, content.get(first).text(), limit);
            if ("FITS".equals(limit)) {
                assertEquals(paragraph.replace("caller", "issuer"), content.get(second).text());
                bothDeliveredTokens = result.selection().usedTokens();
            } else {
                assertNull(content.get(second).text(), limit);
                assertEquals(limit, content.get(second).reason());
            }
            assertTrue(result.selection().usedTokens() <= tokens);
            assertTrue(result.warnings().stream().anyMatch(value -> value.startsWith("PASSAGE_BUDGET_RELEASED_TOKENS=")));
        }

        var metadataOnly = selection(List.of(firstFile, secondFile));
        ContextRequest base = questionRequest(projectId, sourceId, revision, metadataOnly.usedTokens(), question);
        ContextRequest targeted = new ContextRequest(base.analysisContext(), base.intent(),
                new UserGuidance(question, null, null, null, null, List.of(first, second)),
                base.validatedInsights(), base.contextPlan(), base.budget(), base.revisionScope(), question);
        var enricher = new SelectedFileContentEnricher(new RepositoryContentPolicy(),
                new SelectedContentAllocationPolicy(), new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);
        var exhausted = enricher.enrich(targeted, metadataOnly);
        assertTrue(exhausted.warnings().contains("QUESTION_TARGET_0_UNSTORED_CONTENT=CONTENT_TOKEN_LIMIT"));
        assertTrue(exhausted.warnings().contains("QUESTION_TARGET_1_UNSTORED_CONTENT=CONTENT_TOKEN_LIMIT"));
        assertEquals(metadataOnly.usedTokens(), exhausted.selection().usedTokens());
    }

    @Test
    void discoveredFilesReuseTheRoomFreedByShortenedPreloadedDocuments() throws IOException {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        String revision = "abc123";
        Files.createDirectories(workspacePath.resolve("src"));
        Files.createDirectories(workspacePath.resolve("docs"));
        List<RepositoryEvidence> selected = new java.util.ArrayList<>();
        // Without a requested file, three documents fill the 12,000-character ceiling
        // before any code file is read, and are only shortened after the code files.
        for (int index = 0; index < 3; index++) {
            String path = "docs/ADR-00" + index + ".md";
            String filler = "Unrelated background text. ".repeat(200);
            Files.writeString(workspacePath.resolve(path),
                    filler + "\n\nThe catalogue lifecycle is canonical in document " + index + ".\n");
            selected.add(discovered(evidence(sourceId, "ADR_DOCUMENT", path, 10, 10))
                    .withContent(new RepositoryEvidenceContent(
                            RepositoryEvidenceContent.Status.TRUNCATED, filler.substring(0, 4_000),
                            "DOCUMENT_LIMIT", "document", "v1", revision)));
        }
        for (int index = 0; index < 4; index++) {
            String path = "src/CatalogueLifecycle" + index + ".java";
            Files.writeString(workspacePath.resolve(path), "class CatalogueLifecycle" + index
                    + " {\n    void synchronizeCatalogueLifecycle() {\n        keepCanonicalStatus();\n    }\n}\n");
            selected.add(discovered(evidence(sourceId, "SOURCE_FILE", path, 90 - index, 90)));
        }
        Source source = source(projectId, sourceId);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, revision));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        var enricher = new SelectedFileContentEnricher(policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()), sources, workspaces);

        var result = enricher.enrich(questionRequest(projectId, sourceId, revision, 12_000,
                "Which catalogue lifecycle status is canonical?"), selection(selected));

        List<RepositoryEvidence> delivered = result.selection().selected();
        for (RepositoryEvidence document : delivered.subList(0, 3)) {
            assertEquals("PASSAGE_ADMITTED", document.content().passage().state());
            assertTrue(document.content().text().contains("catalogue lifecycle is canonical"));
        }
        for (RepositoryEvidence file : delivered.subList(3, 6)) {
            assertEquals(RepositoryEvidenceContent.Status.COMPLETE, file.content().status(),
                    file.content().reason());
            assertTrue(file.content().text().contains("keepCanonicalStatus();"));
        }
        assertNull(delivered.get(6).content().text());
        assertEquals("ENRICHED_FILE_LIMIT", delivered.get(6).content().reason());
        assertTrue(result.selection().usedTokens() <= 12_000);
        assertTrue(delivered.stream().map(item -> item.content().text())
                .filter(java.util.Objects::nonNull).mapToInt(String::length).sum()
                <= policy.getMaxTotalCharacters());
        assertEquals(6, delivered.stream().filter(item -> item.content().text() != null).count());
        assertTrue(result.warnings().contains("CONTENT_ENRICHMENT_SKIPPED"));

        // With one fewer file every loss is recovered, so none may stay reported.
        var recovered = enricher.enrich(questionRequest(projectId, sourceId, revision, 12_000,
                "Which catalogue lifecycle status is canonical?"), selection(selected.subList(0, 6)));
        assertTrue(recovered.selection().selected().stream()
                .allMatch(item -> item.content().text() != null));
        assertFalse(recovered.warnings().contains("CONTENT_ENRICHMENT_SKIPPED"));
        assertFalse(recovered.warnings().contains("CONTENT_ENRICHMENT_LIMIT_APPLIED"));
    }

    private RepositoryEvidence discovered(RepositoryEvidence item) {
        Map<String, String> metadata = new java.util.HashMap<>(item.extractionMetadata());
        metadata.put("questionDiscovery", "matched");
        return item.withExtractionMetadata(metadata);
    }

    private ContextRequest request(UUID projectId, int maximumTokens) {
        AnalysisContext context = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "DevLog", "devlog",
                        null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(),
                        AnalysisType.ARCHITECTURE_REVIEW, "story", "v1",
                        AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of());
        return new ContextRequest(context, null, null, List.of(), null,
                new RepositoryContext.ContextBudget(60, 500, 20, maximumTokens));
    }

    private EvidenceSelector.SelectionResult selection(
            List<RepositoryEvidence> selected
    ) {
        List<RepositoryContext.SelectionDecision> decisions = selected.stream()
                .map(value -> new RepositoryContext.SelectionDecision(
                        value.reference(), true, "SELECTED_BY_RANK_AND_DIVERSITY",
                        value.relevanceScore(), value.estimatedTokens()))
                .toList();
        int tokens = selected.stream().mapToInt(RepositoryEvidence::estimatedTokens).sum();
        return new EvidenceSelector.SelectionResult(selected, decisions, tokens);
    }

    private RepositoryEvidence evidence(UUID sourceId, String kind, String path) {
        return evidence(sourceId, kind, path, 0, 0);
    }

    private RepositoryEvidence evidence(
            UUID sourceId,
            String kind,
            String path,
            int finalScore,
            int semanticStrength
    ) {
        EvidenceScore score = new EvidenceScore("test", Map.of(), Map.of(), finalScore,
                List.of(), new EvidenceScore.MatchStrength(semanticStrength, 0));
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                kind, (kind.equals("CONFIG_FILE") ? "config:" : "file:") + path,
                path, Instant.EPOCH, score, List.of(),
                new RepositoryEvidence.EvidenceProvenance("REPOSITORY_STRUCTURE",
                        sourceId.toString(), path, "structure:" + path),
                Map.of("collectorId", "repository-structure",
                        "collectorVersion", "v2", "resolvedRevision", "abc123"),
                Math.max(1, (path.length() * 2 + 3) / 4),
                List.of("COLLECTED_NOT_RANKED"));
    }

    private RepositoryEvidence scoredEvidence(
            UUID sourceId, String kind, String path, String summary, int score) {
        EvidenceScore evidenceScore = new EvidenceScore("fixture", Map.of(), Map.of(),
                score, List.of(), new EvidenceScore.MatchStrength(score, 0));
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                kind, "file:" + path, summary, Instant.EPOCH, evidenceScore, List.of(),
                new RepositoryEvidence.EvidenceProvenance("REPOSITORY_STRUCTURE",
                        sourceId.toString(), path, "fixture:" + path),
                Map.of("collectorId", "repository-structure",
                        "collectorVersion", "v2", "resolvedRevision",
                        "pinned-fixture-revision"),
                Math.max(1, (path.length() * 2 + 3) / 4),
                List.of("FIXTURE_EVIDENCE"));
    }

    private ContextRequest questionRequest(UUID projectId, UUID sourceId, String revision) {
        return questionRequest(projectId, sourceId, revision, 12_000,
                "engineering story context investigation action orchestration "
                        + "endpoint request integration");
    }

    private ContextRequest questionRequest(UUID projectId, UUID sourceId,
            String revision, int maximumTokens, String question) {
        ContextRequest base = request(projectId, maximumTokens);
        EvidencePrecisionPolicy precision = new EvidencePrecisionPolicy(
                "fixture-precision", "v1", 30, 0, 100, 100, 101);
        var profile = new ContextProfileDefinition("technical-question-fixture",
                ContextProfile.ENGINEERING_STORY, "v1", Map.of(),
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1, 100, precision);
        var plan = new ContextPlan("fixture-plan", List.of(profile), Map.of(),
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1,
                precision, List.of());
        var intent = new IntentDefinition("fixture-intent", "v1", question,
                List.of(), List.of(), Map.of(), "fixture-prompt");
        return new ContextRequest(base.analysisContext(), intent,
                new UserGuidance(question, null, null, null, null, List.of()),
                List.of(), plan, base.budget(),
                new RepositoryRevisionScope(projectId, sourceId, revision,
                        workspacePath, RepositoryRevisionScope.SOURCE_REQUESTED),
                question);
    }
}
