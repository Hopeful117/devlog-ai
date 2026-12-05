package com.hopeful117.devlogai.storycontextanalysis;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryScanner;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.contracts.engineeringcontext.ContextRequestEcho;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextFreshness;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextMetadata;
import com.hopeful117.devlogai.contracts.engineeringcontext.EvidenceRef;
import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import com.hopeful117.devlogai.engineeringcontext.CanonicalEngineeringContext;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextProfile;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextDiagnostics;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.collector.EvidenceFactory;
import com.hopeful117.devlogai.repositorycontext.collector.RepositoryStructureCollector;
import com.hopeful117.devlogai.repositorycontext.enrichment.RepositoryContentPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedContentAllocationPolicy;
import com.hopeful117.devlogai.repositorycontext.enrichment.SelectedFileContentEnricher;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
import com.hopeful117.devlogai.repositorycontext.selection.BudgetedDiverseEvidenceSelector;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.repositorycontext.ranking.DeterministicEvidenceRanker;
import com.hopeful117.devlogai.repositorycontext.ranking.RetrievalFusionService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.storycontextanalysis.usecase.StoryContextAgentProjectionV1;
import com.hopeful117.devlogai.storycontextanalysis.usecase.ContextLossLedger;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mockito;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.when;

/**
 * Explicit provider-free fixture integration: selected artifact fixture →
 * Core enrichment and projection → Python prompt builder → in-memory mock.
 * The independent 0283 fixture also exercises candidate retrieval and selection.
 */
class Story0282PassageDeliveryIntegrationTest {
    private static final String REVISION = "aef835b6f1aab79ad0abbd4baf6c532dd07a5d05";
    private static final int INDEPENDENT_BASELINE_REQUEST_BYTES = 196_726;
    private static final String PROJECT_SLUG = "story-0282-fixture";
    private static final String INTENT = "engineering-story-context-analysis";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @TempDir Path temp;

    @Test
    void q5BisAndQ8BisReachTheInMemoryMockBoundaryFromSelectedArtifacts() throws Exception {
        String python = System.getProperty("story0282.python");
        Assumptions.assumeTrue(python != null && !python.isBlank(),
                "Set -Dstory0282.python to the isolated AI Engine Python interpreter");
        Path root = repositoryRoot();

        Scenario q5 = scenario(root, "Q5 bis",
                "Held-out v5 fails all 5 pairs where chunk 0 is the second hit; "
                        + "S2 and S4 recover 4 of them. Explain why the near-tie threshold "
                        + "rests only on V05 and T13 and why no v5 pair falls below 0.007.",
                Map.of("docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md",
                        "ADR_DOCUMENT",
                        "docs/stories/0279-adr-excerpt-best-chunk-first/story.md",
                        "STORY_DOCUMENT"),
                Map.of(
                        "docs/stories/0279-adr-excerpt-best-chunk-first/story.md",
                        List.of("Held-out v5", "fails all 5 pairs",
                                "S2 and S4 recover 4 of them"),
                        "docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md",
                        List.of("threshold rests on V05 and T13 only")));
        Scenario q8 = scenario(root, "Q8 bis",
                "ADR-067 says 'Confidence cannot promote one semantic category'. "
                        + "Show the Java branch whose error is 'Objective understanding "
                        + "references unauthorized evidence' and the test "
                        + "rejectsUnauthorizedObjectiveUnderstandingEvidence.",
                Map.of(
                        "docs/decisions/ADR-067.md", "ADR_DOCUMENT",
                        "backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidator.java",
                        "SOURCE_FILE",
                        "backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidatorTest.java",
                        "TEST_FILE",
                        "backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCase.java",
                        "SOURCE_FILE",
                        "backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/AnalyzeStoryContextUseCaseTest.java",
                        "TEST_FILE"),
                Map.of(
                        "docs/decisions/ADR-067.md",
                        List.of("Confidence cannot promote one semantic category"),
                        "backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidator.java",
                        List.of("Objective understanding references unauthorized evidence"),
                        "backend/src/test/java/com/hopeful117/devlogai/storycontextanalysis/usecase/StoryContextResultValidatorTest.java",
                        List.of("rejectsUnauthorizedObjectiveUnderstandingEvidence")));

        Delivery q5Delivery = validateScenario(root, python, q5);
        String report = projectedBody(q5Delivery, "docs/evaluation/story-0279-adr-excerpt-best-chunk-first-report.md");
        assertTrue(report.contains("**S4 (live)** | D1 replay | R0 replay"));
        assertTrue(report.contains("| **Held-out v5** | 16 | **0.562** (9) | 0.312 (5) | 0.562"));
        assertTrue(report.contains("occur with chunk 0 first\n  or absent"));
        assertTrue(report.contains("Z07, Z08, Z15 and Z16 are gained"));
        validateScenario(root, python, q8);
    }

    private String projectedBody(Delivery delivery, String path) {
        Map<?, ?> context = (Map<?, ?>) delivery.projection().get("context");
        return ((List<?>) context.get("repositoryEvidence")).stream()
                .map(item -> (Map<?, ?>) item)
                .filter(item -> path.equals(((Map<?, ?>) item.get("provenance")).get("originatingFile")))
                .map(item -> (String) ((Map<?, ?>) item.get("content")).get("text"))
                .findFirst().orElseThrow();
    }

    @Test
    void independentSyntheticCaseAndQ7DoNotManufactureRelations() throws Exception {
        String python = System.getProperty("story0282.python");
        Assumptions.assumeTrue(python != null && !python.isBlank(),
                "Set -Dstory0282.python to the isolated AI Engine Python interpreter");
        Path root = repositoryRoot();

        Path synthetic = temp.resolve("synthetic/src/CallbackLedger.java");
        Files.createDirectories(synthetic.getParent());
        Files.writeString(synthetic, """
                package synthetic;
                final class CallbackLedger {
                    // project-specific invented identifier
                    void persistAcceptedSnapshotBeforeAcknowledgement() {
                        acceptedSnapshotStore.save(result);
                        callbackAcknowledger.confirm(result.id());
                    }
                }
                """);
        Scenario syntheticCase = new Scenario("independent-synthetic",
                "Where does CallbackLedger persist the accepted snapshot before acknowledgement?",
                Map.of("src/CallbackLedger.java", "SOURCE_FILE"),
                Map.of("src/CallbackLedger.java",
                        List.of("persistAcceptedSnapshotBeforeAcknowledgement",
                                "acceptedSnapshotStore.save")));
        validateScenario(root, python, syntheticCase, temp.resolve("synthetic"));

        Scenario q7 = scenario(root, "Q7 negative",
                "Does temporal proximity between ADR-067 acceptance and implementation of "
                        + "DevLogStoryAgentService establish causality? 'Confidence cannot "
                        + "promote one semantic category'; assess whether causality is established.",
                Map.of(
                        "docs/decisions/ADR-067.md", "ADR_DOCUMENT",
                        "backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java",
                        "SOURCE_FILE"),
                Map.of(
                        "docs/decisions/ADR-067.md",
                        List.of("TEMPORAL_PROXIMITY",
                                "Confidence cannot promote one semantic category"),
                        "backend/src/main/java/com/hopeful117/devlogai/storycontextanalysis/usecase/DevLogStoryAgentService.java",
                        List.of("DevLogStoryAgentService")));
        Delivery delivery = validateScenario(root, python, q7);
        assertTrue(delivery.projection().get("context") instanceof Map<?, ?>);
        assertTrue(((Map<?, ?>) delivery.projection().get("context"))
                .get("relations") instanceof Map<?, ?>);
        assertTrue(((Map<?, ?>) ((Map<?, ?>) delivery.projection().get("context"))
                .get("relations")).isEmpty(),
                "co-presence of ADR and implementation must not create a causal edge");
        assertFalse(MAPPER.writeValueAsString(delivery.projection()).contains("CAUSED_BY"));
    }

    private Delivery validateScenario(Path root, String python, Scenario scenario)
            throws Exception {
        return validateScenario(root, python, scenario, null);
    }

    @Test
    void questionDiscoversAndDeliversIndependentEvidence() throws Exception {
        String python = System.getProperty("story0282.python");
        Assumptions.assumeTrue(python != null && !python.isBlank(),
                "Set -Dstory0282.python to the isolated AI Engine Python interpreter");
        Path workspace = temp.resolve("scoped-fixture");
        String source = "module/src/main/java/Zulu.java";
        String test = "module/src/test/java/ZuluTest.java";
        String guide = "module/docs/zulu.md";
        for (int i = 0; i < 44; i++) {
            writeFixture(workspace, "module/src/main/java/Filler" + i + ".java",
                    "// unrelated inventory description\n".repeat(75));
        }
        writeFixture(workspace, source, """
                final class Zulu {
                    void publishFencingNonce() { registry.store(nonce); }
                }
                """);
        writeFixture(workspace, test, """
                final class ZuluTest {
                    void checkFencingNonce() { assertEquals(nonce, registry.latest()); }
                }
                """);
        writeFixture(workspace, guide, """
                ## Fencing nonce

                A fencing nonce must be persisted before issuing a lease,
                except for a read-only lease.
                """);
        writeFixture(workspace, "outside/docs/zulu.md",
                "A fencing nonce must be persisted before issuing a lease.");
        Files.createSymbolicLink(workspace.resolve("module/docs/escape.md"),
                workspace.resolve("outside/docs/zulu.md"));
        Scenario scenario = new Scenario("0283-independent",
                "Where is the fencing nonce published, verified and qualified?",
                Map.of(), Map.of(source, List.of("publishFencingNonce() { registry.store(nonce); }"),
                        test, List.of("assertEquals(nonce, registry.latest());"),
                        guide, List.of("A fencing nonce must be persisted before issuing a lease,\n"
                                + "except for a read-only lease.")));
        Delivery delivery = validateScenario(repositoryRoot(), python, scenario, workspace,
                List.of("module"));
        Map<?, ?> beforeAfter = (Map<?, ?>) delivery.metrics().get("beforeAfter");
        Map<?, ?> delivered = (Map<?, ?>) beforeAfter.get("expectedMarkersAfter");
        if (!Boolean.getBoolean("story0283.measureBaseline")) {
            assertEquals(scenario.expectedMarkers(), delivered);
            assertTrue(((Number) delivery.metrics().get("completeMockRequestBytes")).intValue()
                    <= INDEPENDENT_BASELINE_REQUEST_BYTES);
            assertEquals(3, ((Number) delivery.metrics().get("usefulUnits")).intValue());
        }
        assertFalse(MAPPER.writeValueAsString(delivery.projection()).contains("outside/docs/"));
        assertFalse(MAPPER.writeValueAsString(delivery.projection()).contains("module/docs/escape.md"));
    }

    private void writeFixture(Path root, String relative, String text) throws Exception {
        Path path = root.resolve(relative);
        Files.createDirectories(path.getParent());
        Files.writeString(path, text);
    }

    private Delivery validateScenario(Path root, String python, Scenario scenario,
            Path customWorkspace) throws Exception {
        return validateScenario(root, python, scenario, customWorkspace, List.of());
    }

    private Delivery validateScenario(Path root, String python, Scenario scenario,
            Path customWorkspace, List<String> discoveryScope) throws Exception {
        boolean discover = !discoveryScope.isEmpty();
        String revision = REVISION;
        UUID projectId = UUID.fromString("28d88061-5821-4193-9c52-8f5ce61bb14d");
        UUID sourceId = UUID.fromString("620278de-f5bd-48e8-ac14-cc9452c6e7c8");
        Path workspace = customWorkspace == null
                ? temp.resolve(scenario.id().replace(' ', '-') + "/workspace")
                : customWorkspace;
        Files.createDirectories(workspace);
        List<RepositoryEvidence> selected = new ArrayList<>();
        for (Map.Entry<String, String> artifact : scenario.artifacts().entrySet().stream()
                .sorted(Map.Entry.comparingByKey()).toList()) {
            Path sourceArtifact = customWorkspace == null
                    ? root.resolve(artifact.getKey()) : customWorkspace.resolve(artifact.getKey());
            Path target = workspace.resolve(artifact.getKey());
            if (!sourceArtifact.equals(target)) {
                Files.createDirectories(target.getParent());
                Files.copy(sourceArtifact, target, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            selected.add(evidence(sourceId, artifact.getValue(), artifact.getKey()));
        }

        Source source = Source.builder().id(sourceId).active(true)
                .type(SourceType.GIT_REPOSITORY)
                .project(Project.builder().id(projectId).build()).build();
        SourceRepository sources = Mockito.mock(SourceRepository.class);
        WorkspaceManager workspaces = Mockito.mock(WorkspaceManager.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaces.synchronize(source, revision)).thenReturn(
                new SynchronizedWorkspace(sourceId, workspace, revision));
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        SelectedFileContentEnricher enricher = new SelectedFileContentEnricher(
                policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()),
                sources, workspaces);

        AnalysisContext analysis = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "DevLog AI",
                        PROJECT_SLUG, null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(),
                        AnalysisType.STORY_CONTEXT_ANALYSIS, "Story 0282",
                        "v1", AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null,
                        Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of());
        List<String> files = discover ? discoveryScope : List.copyOf(scenario.artifacts().keySet());
        var precision = new com.hopeful117.devlogai.repositorycontext.intelligence.EvidencePrecisionPolicy(
                "story0282-fixture", "v1", 30, 0, 100, 100, 101);
        var weights = Map.of(com.hopeful117.devlogai.repositorycontext.intelligence
                .EvidenceCriterion.SEMANTIC_RELEVANCE, 100);
        var profile = new com.hopeful117.devlogai.repositorycontext.intelligence.ContextProfileDefinition(
                "story0282-fixture", ContextProfile.ENGINEERING_STORY, "v1",
                weights, List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1,
                100, precision);
        var plan = new com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan(
                "story0282-fixture", List.of(profile), weights,
                List.of(RepositoryContextLayer.RELATED_SOURCE_CODE), 1, precision, List.of());
        var intent = new IntentDefinition(INTENT, "v1", discover ? "Prepare verification" : scenario.question(),
                List.of(), List.of(), Map.of(), "fixture-prompt");
        ContextRequest request = new ContextRequest(analysis, intent,
                new UserGuidance(discover ? "Inspect module" : scenario.question(), null, null, null, null, files),
                List.of(), plan, new RepositoryContext.ContextBudget(
                        60, 500, 20, 12_000),
                new RepositoryRevisionScope(projectId, sourceId, revision,
                        workspace, RepositoryRevisionScope.SOURCE_REQUESTED),
                scenario.question());
        List<RepositoryContext.SelectionDecision> decisions = selected.stream()
                .map(item -> new RepositoryContext.SelectionDecision(
                        item.reference(), true, "SELECTED_BY_REQUESTED_FILE", 100,
                        item.estimatedTokens())).toList();
        int selectedTokens = selected.stream().mapToInt(
                RepositoryEvidence::estimatedTokens).sum();
        EvidenceSelector.SelectionResult selection = new EvidenceSelector.SelectionResult(
                selected, decisions, selectedTokens);
        List<RepositoryEvidence> nominated = selected;
        List<String> collectorWarnings = List.of();
        if (discover) {
            CollectorLimits limits = new CollectorLimits();
            var collector = new RepositoryStructureCollector(new SecureRepositoryScanner(limits),
                    sources, workspaces, new EvidenceFactory());
            org.springframework.test.util.ReflectionTestUtils.invokeMethod(
                    collector, "setContentReader", new SecureRepositoryContentReader(limits));
            var result = collector.collectWithDiagnostics(request);
            var candidates = result.evidence();
            nominated = candidates;
            collectorWarnings = result.warnings();
            var ranker = new DeterministicEvidenceRanker(new RetrievalFusionService(1, 1));
            selection = new BudgetedDiverseEvidenceSelector().select(ranker.rank(candidates, request), request);
            Set<String> candidatePaths = candidates.stream()
                    .map(item -> item.provenance().originatingFile()).filter(java.util.Objects::nonNull)
                    .collect(java.util.stream.Collectors.toSet());
            if (Boolean.getBoolean("story0283.measureBaseline")) {
                assertTrue(scenario.expectedMarkers().keySet().stream().anyMatch(path -> !candidatePaths.contains(path)));
            } else {
                assertTrue(candidatePaths.containsAll(scenario.expectedMarkers().keySet()));
                ContextRequest contrasting = new ContextRequest(analysis, request.intent(), request.guidance(),
                        request.validatedInsights(), request.contextPlan(), request.budget(),
                        request.revisionScope(), "Where is the unrelated inventory described?");
                Set<String> contrastingPaths = collector.collect(contrasting).stream()
                        .map(item -> item.provenance().originatingFile()).filter(java.util.Objects::nonNull)
                        .collect(java.util.stream.Collectors.toSet());
                assertTrue(scenario.expectedMarkers().keySet().stream().anyMatch(path -> !contrastingPaths.contains(path)));
                assertTrue(collectorWarnings.stream().anyMatch(warning -> warning.startsWith("QUESTION_DISCOVERY_MATCHED=")));
            }
            System.out.println("STORY0283_CANDIDATES=" + candidates.stream()
                    .map(item -> item.provenance().originatingFile()).filter(java.util.Objects::nonNull).toList());
        }

        ContextRequest baselineRequest = new ContextRequest(request.analysisContext(),
                request.intent(), request.guidance(), request.validatedInsights(),
                request.contextPlan(), request.budget(), request.revisionScope(), null);
        var baselineEnrichment = enricher.enrich(baselineRequest, selection);
        Map<String, String> baselineTexts = new LinkedHashMap<>();
        Map<String, String> baselineStatuses = new LinkedHashMap<>();
        for (RepositoryEvidence item : baselineEnrichment.selection().selected()) {
            if (item.content() != null && item.content().text() != null) {
                baselineTexts.put(item.provenance().originatingFile(), item.content().text());
                baselineStatuses.put(item.provenance().originatingFile(),
                        item.content().status().name());
            }
        }
        var enriched = enricher.enrich(request, selection);
        List<RepositoryEvidence> evidence = enriched.selection().selected();
        assertTrue(enriched.selection().usedTokens() <= request.budget().maximumTokens());
        assertTrue(discover || evidence.stream().allMatch(item -> item.content() != null
                && item.content().passage() != null
                && "PASSAGE_ADMITTED".equals(item.content().passage().state())),
                () -> scenario.id() + " did not localize/admit every selected artifact: "
                        + evidence.stream().map(item -> item.kind() + ":"
                        + (item.content() == null ? "missing" : item.content().reason())).toList());

        List<RepositoryContext.CandidateMetadata> candidates = nominated.stream()
                .map(item -> new RepositoryContext.CandidateMetadata(item.reference(),
                        item.kind(), item.provenance().originatingFile(), 100,
                        "REPOSITORY", List.of())).toList();
        List<String> warnings = new ArrayList<>(enriched.warnings());
        warnings.addAll(collectorWarnings);
        RepositoryContext context = new RepositoryContext(
                "engineering-context-v2", ContextProfile.ENGINEERING_STORY,
                List.of("story0282-fixture"), "story0282-fixture", List.of(),
                evidence, Map.of(RepositoryContextLayer.RELATED_SOURCE_CODE, evidence.size()),
                RepositoryContextDiagnostics.empty(), request.budget(),
                enriched.selection().usedTokens(), candidates.size(), candidates.size() - evidence.size(),
                candidates.size() > evidence.size(),
                enriched.selection().decisions(), warnings, "a".repeat(64), candidates,
                request.revisionScope());

        Map<String, String> trust = new LinkedHashMap<>();
        Map<String, RepositoryEvidence.EvidenceProvenance> provenance = new LinkedHashMap<>();
        List<EvidenceRef> authorized = new ArrayList<>();
        for (RepositoryEvidence item : evidence) {
            trust.put(item.reference(), "ADR_DOCUMENT".equals(item.kind())
                    ? "HUMAN_AUTHORED" : "TECHNICAL_EVIDENCE");
            provenance.put(item.reference(), item.provenance());
            authorized.add(new EvidenceRef(item.reference(),
                    "devlog://evidence/" + item.provenance().originatingFile()));
        }
        EngineeringContext projectionContext = new EngineeringContext(
                new ProjectContext(projectId, "DevLog AI", PROJECT_SLUG, null,
                        "ACTIVE", List.of()),
                INTENT, List.of(),
                new EngineeringContextMetadata(evidence.size(), evidence.size(),
                        false, enriched.selection().usedTokens(),
                        "a".repeat(64), enriched.warnings(),
                        new EngineeringContextFreshness("FRESH", revision, revision, List.of())),
                List.of(), new ContextRequestEcho(PROJECT_SLUG, INTENT, files, null));
        CanonicalEngineeringContext canonical = new CanonicalEngineeringContext(
                projectionContext, context, "a".repeat(64), "engineering-context-v2",
                new ContextRequestEcho(PROJECT_SLUG, INTENT, files, null),
                Map.of("sourceRevision", Map.of("kind", "PROJECT_REVISION",
                         "project", PROJECT_SLUG, "revision", revision)),
                Map.of("candidateCount", evidence.size(), "selectedCount", evidence.size(),
                        "discardedCount", 0,
                        "usedTokens", enriched.selection().usedTokens(),
                        "budget", request.budget().maximumTokens()),
                RepositoryContextDiagnostics.empty(), Map.of(), provenance, trust, authorized);
        Map<String, Object> projection = StoryContextAgentProjectionV1.build(
                canonical, PROJECT_SLUG, null, INTENT, files, null,
                scenario.question(), MAPPER);
        if (!discover) {
            assertEquals(StoryContextAgentProjectionV1.V3_PROJECTION_VERSION,
                    projection.get("projectionVersion"));
        }
        List<RepositoryEvidence> withPassages = evidence.stream()
                .filter(item -> item.content() != null && item.content().passage() != null
                        && "PASSAGE_ADMITTED".equals(item.content().passage().state())).toList();
        assertProjectedTextMatchesPinnedSource(withPassages, workspace);
        CanonicalEngineeringContext unauthorized = new CanonicalEngineeringContext(
                canonical.projection(), canonical.repositoryContext(), canonical.contextDigest(),
                canonical.contextVersion(), canonical.requestEcho(), canonical.freshness(),
                canonical.accounting(), canonical.diagnostics(), canonical.relationsByReference(),
                canonical.provenanceByReference(), canonical.trustByReference(), List.of());
        Map<String, Object> suppressed = StoryContextAgentProjectionV1.build(
                unauthorized, PROJECT_SLUG, null, INTENT, files, null,
                scenario.question(), MAPPER);
        assertFalse(StoryContextAgentProjectionV1.V3_PROJECTION_VERSION
                .equals(suppressed.get("projectionVersion")));
        String suppressedJson = MAPPER.writeValueAsString(suppressed);
        for (RepositoryEvidence item : withPassages) {
            assertFalse(suppressedJson.contains(item.content().text()),
                    "unauthorized passage content must not reach projection");
        }

        Map<String, Object> payload = Map.of(
                "scenario", scenario.id(),
                "projection", projection,
                "baselineTexts", baselineTexts,
                "baselineStatuses", baselineStatuses,
                "expectedMarkers", scenario.expectedMarkers(),
                "requireMarkers", !Boolean.getBoolean("story0283.measureBaseline"));
        ProcessBuilder builder = new ProcessBuilder(python, "-m",
                "evaluations.story0282_mock_boundary")
                .directory(root.resolve("ai-engine").toFile())
                .redirectError(ProcessBuilder.Redirect.INHERIT);
        String pythonPath = builder.environment().get("PYTHONPATH");
        builder.environment().put("PYTHONPATH", root.resolve("ai-engine")
                + (pythonPath == null || pythonPath.isBlank() ? "" : ":" + pythonPath));
        Process process = builder.start();
        process.getOutputStream().write(MAPPER.writeValueAsBytes(payload));
        process.getOutputStream().close();
        String output = new String(process.getInputStream().readAllBytes(),
                java.nio.charset.StandardCharsets.UTF_8);
        assertEquals(0, process.waitFor(), output);
        @SuppressWarnings("unchecked")
        Map<String, Object> metrics = MAPPER.readValue(output, Map.class);
        assertEquals(scenario.id(), metrics.get("scenario"));
        long projectedPassages = withPassages.size();
        assertEquals(projectedPassages, ((Number) metrics.get("passageCount")).longValue());
        assertEquals("UNKNOWN", metrics.get("modelUse"));
        ContextLossLedger ledger = ContextLossLedger.capture(
                canonical, projection, null, MAPPER);
        Map<?, ?> passageDelivery = (Map<?, ?>) ledger.projection().get("passageDelivery");
        if (!discover || projectedPassages > 0) {
            assertEquals(projectedPassages,
                    ((Number) passageDelivery.get("projectedCount")).longValue());
            assertEquals(0, ((Number) passageDelivery.get("serializedCount")).intValue(),
                    "Core does not observe the downstream mock boundary");
            assertEquals("NOT_OBSERVED_IN_CORE", passageDelivery.get("serializedObservation"));
            assertEquals(((Number) metrics.get("passageCount")).longValue(),
                    ((Number) passageDelivery.get("projectedCount")).longValue(),
                    "the independent mock capture count must reconcile with Core projected count");
        }
        System.out.println("STORY0282_PROVIDER_FREE_METRICS=" + output);
        return new Delivery(projection, metrics);
    }

    private void assertProjectedTextMatchesPinnedSource(
            List<RepositoryEvidence> evidence, Path workspace) throws Exception {
        for (RepositoryEvidence item : evidence) {
            String[] lines = Files.readString(workspace.resolve(
                    item.provenance().originatingFile())).split("\\R", -1);
            var range = item.content().passage();
            if (range.segments().isEmpty()) {
                String exact = String.join("\n", java.util.Arrays.copyOfRange(
                        lines, range.startLine() - 1, range.endLine()));
                assertEquals(exact, item.content().text());
                continue;
            }
            for (var segment : range.segments()) {
                String exact = String.join("\n", java.util.Arrays.copyOfRange(
                        lines, segment.startLine() - 1, segment.endLine()));
                String text = item.content().text();
                assertEquals(exact, text.substring(text.offsetByCodePoints(0, segment.textStartOffset()),
                        text.offsetByCodePoints(0, segment.textEndOffset())));
            }
            assertEquals(range.segments().getLast().textEndOffset(),
                    item.content().text().codePointCount(0, item.content().text().length()));
        }
    }

    private RepositoryEvidence evidence(UUID sourceId, String kind, String path) {
        EvidenceScore score = new EvidenceScore("story0282-fixture", Map.of(),
                Map.of(), 100, List.of(),
                new EvidenceScore.MatchStrength(100, 100));
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                kind, "file:" + path + "@" + REVISION, path, Instant.EPOCH,
                score, List.of(),
                new RepositoryEvidence.EvidenceProvenance("REPOSITORY",
                        sourceId.toString(), path, "fixture:" + path),
                Map.of("collectorId", "story0282-fixture",
                        "resolvedRevision", REVISION),
                Math.max(1, (path.length() + 3) / 4),
                List.of("SELECTED_BY_REQUESTED_FILE"));
    }

    private Scenario scenario(Path root, String id, String question,
            Map<String, String> artifacts, Map<String, List<String>> markers) throws Exception {
        for (String path : artifacts.keySet()) {
            assertTrue(Files.isRegularFile(root.resolve(path)), "missing fixture " + path);
        }
        return new Scenario(id, question, artifacts, markers);
    }

    private Path repositoryRoot() {
        Path cwd = Path.of(System.getProperty("user.dir")).toAbsolutePath();
        if (Files.isDirectory(cwd.resolve("ai-engine"))) return cwd;
        return cwd.getParent();
    }

    private record Scenario(String id, String question,
            Map<String, String> artifacts, Map<String, List<String>> expectedMarkers) { }

    private record Delivery(Map<String, Object> projection,
            Map<String, Object> metrics) { }
}
