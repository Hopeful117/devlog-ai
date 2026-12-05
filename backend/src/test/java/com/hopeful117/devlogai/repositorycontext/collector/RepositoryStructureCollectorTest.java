package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.collection.collector.CollectionContext;
import com.hopeful117.devlogai.collection.collector.CollectorLimits;
import com.hopeful117.devlogai.collection.collector.RepositoryFile;
import com.hopeful117.devlogai.collection.collector.RepositoryScan;
import com.hopeful117.devlogai.collection.collector.SecureRepositoryScanner;
import com.hopeful117.devlogai.collection.workspace.SynchronizedWorkspace;
import com.hopeful117.devlogai.collection.workspace.WorkspaceManager;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.intent.model.UserGuidance;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.exception.SourceSelectionException;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.ArgumentMatchers.eq;

@ExtendWith(MockitoExtension.class)
class RepositoryStructureCollectorTest {

    @Mock
    private SecureRepositoryScanner scanner;

    @Mock
    private CollectorLimits limits;

    @Mock
    private SourceRepository sourceRepository;

    @Mock
    private WorkspaceManager workspaceManager;

    private EvidenceFactory evidenceFactory;

    private RepositoryStructureCollector collector;

    private UUID projectId;
    private UUID analysisId;
    private UUID sourceId;

    @TempDir
    Path tempDir;

    @BeforeEach
    void setUp() {
        evidenceFactory = new EvidenceFactory();
        collector = new RepositoryStructureCollector(
                scanner, sourceRepository, workspaceManager, evidenceFactory);

        projectId = UUID.randomUUID();
        analysisId = UUID.randomUUID();
        sourceId = UUID.randomUUID();
    }

    @Test
    void producesRelatedSourceCodeLayer() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("src/main/java/com/App.java", 500, null),
                        new RepositoryFile("pom.xml", 200, null)),
                2, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        assertFalse(evidence.isEmpty());
        for (RepositoryEvidence item : evidence) {
            assertEquals(RepositoryContextLayer.RELATED_SOURCE_CODE, item.layer());
        }
        RepositoryEvidence aggregate = evidence.stream()
                .filter(item -> "MODULE_SUMMARY".equals(item.kind()))
                .findFirst().orElseThrow();
        assertEquals("NON_EXPANDABLE_STRUCTURE_PROJECTION",
                aggregate.extractionMetadata().get("referenceSemantics"));
        assertEquals(sourceId.toString(), aggregate.extractionMetadata().get("sourceId"));
        assertEquals("abc123", aggregate.extractionMetadata().get("resolvedRevision"));
    }

    @Test
    void producesSourceFileEvidenceForSourceFiles() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("src/main/java/com/hopeful117/App.java", 500, null),
                        new RepositoryFile("src/main/java/com/hopeful117/Service.java", 300, null),
                        new RepositoryFile("README.md", 100, null)),
                3, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        List<RepositoryEvidence> sourceFileEvidence = evidence.stream()
                .filter(e -> "SOURCE_FILE".equals(e.kind()))
                .toList();
        assertEquals(2, sourceFileEvidence.size());
        for (RepositoryEvidence item : sourceFileEvidence) {
            assertTrue(item.provenance().originatingFile().startsWith("src/main/java/"));
            assertTrue(item.summary().contains("src/main/java/"));
            assertEquals("abc123",
                    item.extractionMetadata().get("resolvedRevision"));
            assertEquals(sourceId.toString(), item.extractionMetadata().get("sourceId"));
            assertEquals("CANONICAL_FILE",
                    item.extractionMetadata().get("referenceSemantics"));
            assertTrue(item.reference().startsWith("file:" + sourceId + ":"));
            assertTrue(item.reference().endsWith("@abc123"));
            assertNull(item.content());
        }
    }

    @Test
    void producesTestFileEvidenceForTestFiles() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("src/test/java/com/hopeful117/AppTest.java", 400, null),
                        new RepositoryFile("src/main/java/com/hopeful117/App.java", 500, null)),
                2, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        List<RepositoryEvidence> testFileEvidence = evidence.stream()
                .filter(e -> "TEST_FILE".equals(e.kind()))
                .toList();
        assertEquals(1, testFileEvidence.size());
        assertTrue(testFileEvidence.getFirst().provenance().originatingFile().contains("src/test/"));
    }

    @Test
    void producesConfigFileEvidenceForConfigFiles() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("pom.xml", 200, null),
                        new RepositoryFile("backend/src/main/resources/application.properties", 100, null),
                        new RepositoryFile("src/main/java/com/App.java", 500, null)),
                3, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        List<RepositoryEvidence> configFileEvidence = evidence.stream()
                .filter(e -> "CONFIG_FILE".equals(e.kind()))
                .toList();
        assertTrue(configFileEvidence.size() >= 1);
        assertTrue(configFileEvidence.stream()
                .anyMatch(e -> e.provenance().originatingFile().equals("pom.xml")));
    }

    @Test
    void producesModuleEvidenceForMultiModuleRepos() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("backend/pom.xml", 200, null),
                        new RepositoryFile("backend/src/main/java/App.java", 500, null),
                        new RepositoryFile("frontend/pom.xml", 200, null),
                        new RepositoryFile("frontend/src/main/ts/App.ts", 300, null)),
                4, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        List<RepositoryEvidence> moduleEvidence = evidence.stream()
                .filter(e -> "MODULE".equals(e.kind()))
                .toList();
        assertFalse(moduleEvidence.isEmpty());
        assertTrue(moduleEvidence.stream()
                .anyMatch(e -> e.summary().contains("backend")));
        assertTrue(moduleEvidence.stream()
                .anyMatch(e -> e.summary().contains("frontend")));
    }

    @Test
    void limitsFileEvidenceItems() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        // Create 50 source files (exceeds MAX_FILE_EVIDENCE_ITEMS = 40)
        List<RepositoryFile> files = new java.util.ArrayList<>();
        for (int i = 0; i < 50; i++) {
            files.add(new RepositoryFile("src/main/java/com/pkg/File" + i + ".java", 100, null));
        }
        RepositoryScan scan = new RepositoryScan(files, 50, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        long fileEvidenceCount = evidence.stream()
                .filter(e -> "SOURCE_FILE".equals(e.kind()))
                .count();
        assertTrue(fileEvidenceCount <= 40);
    }

    @Test
    void prioritizesFilesMatchingStoryTerms() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("src/main/java/com/other/Unrelated.java", 100, null),
                        new RepositoryFile("src/main/java/com/auth/AuthService.java", 200, null),
                        new RepositoryFile("src/main/java/com/auth/AuthConfig.java", 150, null),
                        new RepositoryFile("src/main/java/com/auth/AuthTest.java", 120, null)),
                4, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        ContextRequest request = createRequestWithObjective("Implement authentication module");
        List<RepositoryEvidence> evidence = collector.collect(request);

        List<RepositoryEvidence> sourceFileEvidence = evidence.stream()
                .filter(e -> "SOURCE_FILE".equals(e.kind()))
                .toList();
        assertFalse(sourceFileEvidence.isEmpty());
        // First evidence item should match 'auth' term
        assertTrue(sourceFileEvidence.getFirst().provenance().originatingFile().toLowerCase().contains("auth"));
    }

    @Test
    void prioritizesFilesMatchingQuestionFocusAndCamelCaseIdentifiers() {
        configureSourceAndScan(List.of(
                new RepositoryFile("backend/src/main/java/com/app/AlphaService.java", 100, null),
                new RepositoryFile("backend/src/main/java/com/app/AuthorizationPersistenceService.java", 100, null)));

        List<RepositoryEvidence> files = fileEvidence(collector.collect(createRequest(
                new UserGuidance("How does authorization persist analysis results?", null,
                        null, null, null, List.of()))));

        assertEquals("backend/src/main/java/com/app/AuthorizationPersistenceService.java",
                files.getFirst().provenance().originatingFile());
    }

    @Test
    void includesExplicitlyRequestedFilesEvenWhenTheyAreNotClassified() {
        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).active(true).build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null))
                .thenReturn(new SynchronizedWorkspace(sourceId, tempDir, "abc123"));
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(new RepositoryScan(
                List.of(new RepositoryFile("README.md", 100, null)), 1, 1, List.of()));

        List<RepositoryEvidence> evidence = collector.collect(createRequest(
                new UserGuidance("Inspect README", null, null, null, null, List.of("README.md"))));

        assertTrue(evidence.stream().anyMatch(value ->
                "README.md".equals(value.provenance().originatingFile())));
    }

    @Test
    void requestedFilesKeepTheirSourceOrTestKind() {
        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).active(true).build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null))
                .thenReturn(new SynchronizedWorkspace(sourceId, tempDir, "abc123"));
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(new RepositoryScan(List.of(
                new RepositoryFile("backend/src/main/java/com/app/StoryService.java", 100, null),
                new RepositoryFile("backend/src/test/java/com/app/StoryServiceTest.java", 100, null),
                new RepositoryFile("docs/decisions/ADR-001.md", 100, null)), 3, 1, List.of()));

        List<RepositoryEvidence> evidence = collector.collect(createRequest(new UserGuidance(
                "Inspect", null, null, null, null, List.of("backend/src", "docs/decisions"))));

        java.util.Map<String, String> kinds = new java.util.HashMap<>();
        evidence.stream().filter(value -> value.provenance() != null
                        && value.provenance().originatingFile() != null)
                .forEach(value -> kinds.put(value.provenance().originatingFile(), value.kind()));
        // Story 0243: a requested Java file is SOURCE_FILE, not the generic CONFIG_FILE.
        assertEquals("SOURCE_FILE", kinds.get("backend/src/main/java/com/app/StoryService.java"));
        assertEquals("TEST_FILE", kinds.get("backend/src/test/java/com/app/StoryServiceTest.java"));
        assertEquals("CONFIG_FILE", kinds.get("docs/decisions/ADR-001.md"));
        assertTrue(evidence.stream().filter(value -> value.provenance() != null
                        && "backend/src/main/java/com/app/StoryService.java".equals(value.provenance().originatingFile()))
                .allMatch(value -> value.reference().startsWith("file:")));
    }

    @Test
    void requestedFilesAreOrderedByRelevanceToTheObjectiveNotByPath() throws java.io.IOException {
        Source source = Source.builder().id(sourceId).type(SourceType.GIT_REPOSITORY).active(true).build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null))
                .thenReturn(new SynchronizedWorkspace(sourceId, tempDir, "abc123"));
        String base = "backend/src/main/java/com/app/storycontextanalysis/";
        java.nio.file.Files.createDirectories(tempDir.resolve(base + "controller"));
        java.nio.file.Files.createDirectories(tempDir.resolve(base + "usecase"));
        java.nio.file.Files.writeString(tempDir.resolve(base + "controller/AaaController.java"),
                "class AaaController { int page; }");
        java.nio.file.Files.writeString(tempDir.resolve(base + "usecase/StoryContextSubmissionService.java"),
                "class StoryContextSubmissionService { void authorizePrincipal() {} void persistAnalysis() {} }");
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(new RepositoryScan(List.of(
                new RepositoryFile(base + "controller/AaaController.java", 40, null),
                new RepositoryFile(base + "usecase/StoryContextSubmissionService.java", 90, null)), 2, 1, List.of()));
        collector.setContentReader(new com.hopeful117.devlogai.collection.collector.SecureRepositoryContentReader(
                new com.hopeful117.devlogai.collection.collector.CollectorLimits()));
        ContextRequest base0 = createRequestWithObjective(
                "How does a Story Context request move from Core authorization to the final persisted analysis?");
        ContextRequest request = new ContextRequest(base0.analysisContext(), base0.intent(),
                new UserGuidance("Inspect", null, null, null, null, List.of("backend/src/main/java/com/app/storycontextanalysis")),
                List.of(), base0.contextPlan(), base0.budget(), null);

        List<RepositoryEvidence> files = collector.collect(request).stream()
                .filter(value -> value.provenance() != null && value.provenance().originatingFile() != null
                        && value.provenance().originatingFile().startsWith(base))
                .toList();

        // Story 0243 (R5): the relevant use case precedes the alphabetically first controller.
        assertEquals(base + "usecase/StoryContextSubmissionService.java",
                files.getFirst().provenance().originatingFile());
        int relevant = Integer.parseInt(files.getFirst().extractionMetadata().get("requestedScopeRelevance"));
        int unrelated = Integer.parseInt(files.getLast().extractionMetadata().get("requestedScopeRelevance"));
        assertTrue(relevant > unrelated);
    }

    @Test
    void producesDiverseFileCandidatesForMultiModuleRepository() {
        List<RepositoryFile> files = new java.util.ArrayList<>();
        files.add(new RepositoryFile(
                "backend/src/main/java/com/example/RepositoryContextEngine.java", 100, null));
        files.add(new RepositoryFile(
                "backend/src/main/java/com/example/RepositoryContextEngineTest.java", 100, null));
        files.add(new RepositoryFile(
                "backend/src/test/java/com/example/RepositoryContextEngineTest.java", 100, null));
        files.add(new RepositoryFile(
                "module-a/src/main/kotlin/com/example/ContextPolicy.kt", 100, null));
        files.add(new RepositoryFile(
                "service/src/main/python/context_builder.py", 100, null));
        files.add(new RepositoryFile("frontend/src/app/context.ts", 100, null));
        files.add(new RepositoryFile("backend/pom.xml", 100, null));
        files.add(new RepositoryFile(
                "backend/src/main/resources/application.properties", 100, null));
        for (int index = 0; index < 50; index++) {
            files.add(new RepositoryFile(
                    "backend/src/test/java/com/example/Other" + index + "Test.java",
                    100, null));
        }
        configureSourceAndScan(files);

        List<RepositoryEvidence> evidence = collector.collect(
                createRequestWithObjective("Repository context policy"));
        List<RepositoryEvidence> fileEvidence = fileEvidence(evidence);

        assertEquals(40, fileEvidence.size());
        assertTrue(fileEvidence.stream().anyMatch(value ->
                value.kind().equals("SOURCE_FILE")
                        && value.provenance().originatingFile().equals(
                        "backend/src/main/java/com/example/RepositoryContextEngine.java")));
        assertTrue(fileEvidence.stream().anyMatch(value ->
                value.kind().equals("SOURCE_FILE")
                        && value.provenance().originatingFile().endsWith(
                        "RepositoryContextEngineTest.java")));
        assertTrue(fileEvidence.stream().anyMatch(value ->
                value.kind().equals("TEST_FILE")));
        assertTrue(fileEvidence.stream().anyMatch(value ->
                value.kind().equals("CONFIG_FILE")
                        && value.provenance().originatingFile().equals("backend/pom.xml")));
        assertEquals("v2", collector.collectorVersion());
        assertTrue(fileEvidence.stream().allMatch(value ->
                value.extractionMetadata().get("collectorId").equals("repository-structure")
                        && value.extractionMetadata().get("collectorVersion").equals("v2")));
        assertTrue(evidence.stream().filter(value -> value.kind().equals("SOURCE_DIRECTORIES"))
                .findFirst().orElseThrow().summary().contains("src/main/java"));
    }

    @Test
    void usesPathSegmentBoundariesForSourceAndTestRoots() {
        configureSourceAndScan(List.of(
                new RepositoryFile("module/src/main/java/Valid.java", 100, null),
                new RepositoryFile("module/not-src/main/java/Invalid.java", 100, null),
                new RepositoryFile("module/src/main/java-copy/Invalid.java", 100, null),
                new RepositoryFile("module/src/test/java/ValidTest.java", 100, null),
                new RepositoryFile("module/contest/helpers/InvalidTest.java", 100, null)));

        List<RepositoryEvidence> evidence = fileEvidence(collector.collect(createRequest()));

        assertEquals(List.of(
                        "module/src/main/java/Valid.java",
                        "module/src/test/java/ValidTest.java"),
                evidence.stream().map(value -> value.provenance().originatingFile()).toList());
    }

    @Test
    void allocatesMixedCandidatesByDeterministicRoundRobin() {
        List<RepositoryFile> files = new java.util.ArrayList<>();
        for (int index = 0; index < 50; index++) {
            files.add(new RepositoryFile(
                    "module/src/main/java/com/example/Source" + index + ".java", 100, null));
            files.add(new RepositoryFile(
                    "module/src/test/java/com/example/Test" + index + ".java", 100, null));
            files.add(new RepositoryFile("config-" + index + "/pom.xml", 100, null));
        }
        configureSourceAndScan(files);

        List<RepositoryEvidence> first = fileEvidence(collector.collect(createRequest()));
        List<RepositoryEvidence> second = fileEvidence(collector.collect(createRequest()));

        assertEquals(40, first.size());
        assertEquals(List.of("SOURCE_FILE", "TEST_FILE", "CONFIG_FILE"),
                first.subList(0, 3).stream().map(RepositoryEvidence::kind).toList());
        assertTrue(first.stream().filter(value -> value.kind().equals("SOURCE_FILE")).count() >= 13);
        assertTrue(first.stream().filter(value -> value.kind().equals("TEST_FILE")).count() >= 13);
        assertTrue(first.stream().filter(value -> value.kind().equals("CONFIG_FILE")).count() >= 13);
        assertEquals(first.stream().map(value -> value.kind() + ":"
                        + value.provenance().originatingFile()).toList(),
                second.stream().map(value -> value.kind() + ":"
                        + value.provenance().originatingFile()).toList());
    }

    @Test
    void redistributesUnusedCapacityToAvailableCategory() {
        List<RepositoryFile> files = new java.util.ArrayList<>();
        for (int index = 0; index < 50; index++) {
            files.add(new RepositoryFile(
                    "module/src/main/java/com/example/Source" + index + ".java", 100, null));
        }
        configureSourceAndScan(files);

        List<RepositoryEvidence> evidence = fileEvidence(collector.collect(createRequest()));

        assertEquals(40, evidence.size());
        assertTrue(evidence.stream().allMatch(value -> value.kind().equals("SOURCE_FILE")));
    }

    @Test
    void producesModuleSummaryEvidence() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("pom.xml", 200, null),
                        new RepositoryFile("module-a/pom.xml", 200, null),
                        new RepositoryFile("module-b/pom.xml", 200, null),
                        new RepositoryFile("src/main/java/App.java", 500, null)),
                4, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        assertTrue(evidence.stream().anyMatch(e -> "MODULE_SUMMARY".equals(e.kind())));
        RepositoryEvidence moduleEvidence = evidence.stream()
                .filter(e -> "MODULE_SUMMARY".equals(e.kind()))
                .findFirst().orElseThrow();
        assertTrue(moduleEvidence.summary().contains("Multi-module"));
        assertTrue(moduleEvidence.summary().contains("2 modules"));
    }

    @Test
    void producesSourceDirectoryEvidence() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));

        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "abc123");
        when(workspaceManager.synchronize(source, null)).thenReturn(workspace);

        RepositoryScan scan = new RepositoryScan(
                List.of(
                        new RepositoryFile("src/main/java/com/App.java", 500, null),
                        new RepositoryFile("src/main/java/com/Service.java", 300, null),
                        new RepositoryFile("src/main/python/main.py", 200, null),
                        new RepositoryFile("README.md", 100, null)),
                4, 1, List.of());
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(scan);

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        assertTrue(evidence.stream().anyMatch(e -> "SOURCE_DIRECTORIES".equals(e.kind())));
        RepositoryEvidence dirEvidence = evidence.stream()
                .filter(e -> "SOURCE_DIRECTORIES".equals(e.kind()))
                .findFirst().orElseThrow();
        assertTrue(dirEvidence.summary().contains("src/main/java"));
        assertTrue(dirEvidence.summary().contains("src/main/python"));
    }

    @Test
    void returnsEmptyListWhenNoSource() {
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of());

        SourceSelectionException failure = assertThrows(SourceSelectionException.class,
                () -> collector.collect(createRequest()));

        assertEquals(SourceSelectionException.Reason.SOURCE_UNAVAILABLE, failure.reason());
    }

    @Test
    void failsExplicitlyWhenMultipleActiveSourcesExist() {
        UUID secondSourceId = UUID.randomUUID();
        Source first = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        Source second = Source.builder()
                .id(secondSourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(first, second));

        SourceSelectionException exception = assertThrows(SourceSelectionException.class,
                () -> collector.collect(createRequest()));

        assertEquals(SourceSelectionException.Reason.AMBIGUOUS_SOURCE, exception.reason());
        assertTrue(exception.getMessage().contains(projectId.toString()));
        assertTrue(exception.getMessage().contains(sourceId.toString()));
        assertTrue(exception.getMessage().contains(secondSourceId.toString()));
    }

    @Test
    void usesExplicitRevisionScopeSourceWithoutConsultingActiveSourceOrdering() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        RepositoryRevisionScope scope = new RepositoryRevisionScope(
                projectId, sourceId, "pinned-revision", tempDir, "EXPLICIT_TEST");
        SynchronizedWorkspace workspace = new SynchronizedWorkspace(
                sourceId, tempDir, "pinned-revision");
        when(sourceRepository.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaceManager.synchronize(source, "pinned-revision"))
                .thenReturn(workspace);
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(
                new RepositoryScan(List.of(), 0, 0, List.of()));

        collector.collect(createRequest(scope));

        verify(sourceRepository, never())
                .findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId);
        verify(workspaceManager).synchronize(eq(source), eq("pinned-revision"));
    }

    @Test
    void doesNotInspectContentsWhenCheckoutNoLongerMatchesThePin() throws Exception {
        Source source = Source.builder().id(sourceId).active(true).type(SourceType.GIT_REPOSITORY).build();
        RepositoryRevisionScope scope = new RepositoryRevisionScope(
                projectId, sourceId, "pinned-revision", tempDir, "EXPLICIT_TEST");
        java.nio.file.Files.createDirectories(tempDir.resolve(".git"));
        java.nio.file.Files.writeString(tempDir.resolve(".git/HEAD"), "a-different-revision\n");
        when(sourceRepository.findByIdAndProject_IdAndActiveTrue(sourceId, projectId))
                .thenReturn(Optional.of(source));
        when(workspaceManager.synchronize(source, scope.resolvedRevision())).thenReturn(
                new SynchronizedWorkspace(sourceId, tempDir, scope.resolvedRevision(),
                        new java.util.concurrent.locks.ReentrantLock()));
        ContextRequest base = createRequest(scope);
        ContextRequest request = new ContextRequest(base.analysisContext(), base.intent(), base.guidance(),
                base.validatedInsights(), base.contextPlan(), base.budget(), scope, "Find fencing nonce evidence");

        var result = collector.collectWithDiagnostics(request);

        assertTrue(result.evidence().isEmpty());
        assertEquals(List.of("REPOSITORY_REVISION_UNAVAILABLE"), result.warnings());
        verify(scanner, never()).scan(any(CollectionContext.class), any());
    }

    @Test
    void returnsEmptyListWhenWorkspaceUnavailable() {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null))
                .thenThrow(new RuntimeException("Workspace unavailable"));

        List<RepositoryEvidence> evidence = collector.collect(createRequest());

        assertTrue(evidence.isEmpty());
    }

    private void configureSourceAndScan(List<RepositoryFile> files) {
        Source source = Source.builder()
                .id(sourceId)
                .type(SourceType.GIT_REPOSITORY)
                .active(true)
                .build();
        when(sourceRepository.findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(projectId))
                .thenReturn(List.of(source));
        when(workspaceManager.synchronize(source, null)).thenReturn(
                new SynchronizedWorkspace(sourceId, tempDir, "abc123"));
        when(scanner.scan(any(CollectionContext.class), any())).thenReturn(
                new RepositoryScan(files, files.size(), 1, List.of()));
    }

    private List<RepositoryEvidence> fileEvidence(List<RepositoryEvidence> evidence) {
        return evidence.stream().filter(value -> value.kind().equals("SOURCE_FILE")
                || value.kind().equals("TEST_FILE")
                || value.kind().equals("CONFIG_FILE")).toList();
    }

    private ContextRequest createRequest() {
        return createRequest((RepositoryRevisionScope) null);
    }

    private ContextRequest createRequest(RepositoryRevisionScope revisionScope) {
        return createRequest(revisionScope, null);
    }

    private ContextRequest createRequest(UserGuidance guidance) {
        return createRequest(null, guidance);
    }

    private ContextRequest createRequest(RepositoryRevisionScope revisionScope, UserGuidance guidance) {
        AnalysisContext analysisContext = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "TestProject",
                        "test-project", "A test project", ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(analysisId,
                        AnalysisType.ARCHITECTURE_REVIEW, "test-intent", "v1",
                        AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of());

        com.hopeful117.devlogai.intent.model.IntentDefinition intent =
                new com.hopeful117.devlogai.intent.model.IntentDefinition(
                        "test-intent", "v1", "Test objective",
                        List.of(com.hopeful117.devlogai.intent.model.InsightType
                                .ARCHITECTURE_DESCRIPTION),
                        List.of("grounded"), Map.of("type", "object"),
                        "test-prompt", List.of("architecture-v1"));

        return new ContextRequest(
                analysisContext,
                intent,
                guidance,
                List.of(),
                mockContextPlan(),
                new RepositoryContext.ContextBudget(10, 100, 5, 1000),
                revisionScope);
    }

    private ContextRequest createRequestWithObjective(String objective) {
        AnalysisContext analysisContext = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "TestProject",
                        "test-project", "A test project", ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(analysisId,
                        AnalysisType.ARCHITECTURE_REVIEW, "test-intent", "v1",
                        AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(),
                List.of(), List.of(), List.of(), List.of());

        com.hopeful117.devlogai.intent.model.IntentDefinition intent =
                new com.hopeful117.devlogai.intent.model.IntentDefinition(
                        "test-intent", "v1", objective,
                        List.of(com.hopeful117.devlogai.intent.model.InsightType
                                .ARCHITECTURE_DESCRIPTION),
                        List.of("grounded"), Map.of("type", "object"),
                        "test-prompt", List.of("architecture-v1"));

        return new ContextRequest(
                analysisContext,
                intent,
                null,
                List.of(),
                mockContextPlan(),
                new RepositoryContext.ContextBudget(10, 100, 5, 1000));
    }

    private ContextPlan mockContextPlan() {
        return new ContextPlan(
                "test-v1",
                List.of(),
                Map.of(),
                List.of(),
                1,
                List.of());
    }
}
