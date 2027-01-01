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
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidenceContent;
import com.hopeful117.devlogai.repositorycontext.RequestedFilesOnly;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;
import com.hopeful117.devlogai.repositorycontext.selection.EvidenceSelector;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.Collectors;
import java.util.stream.IntStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Story 0328: requested files receive their text as far as the existing budget allows. */
class RequestedFileDeliveryTest {
    private static final String QUESTION = "Was the ledger reconciliation delivered?";

    @TempDir
    Path workspacePath;

    private final UUID projectId = UUID.randomUUID();
    private final UUID sourceId = UUID.randomUUID();

    @Test
    void fillsTheCeilingWithOneLargeFileAndKeepsTheRelevantUnit() throws IOException {
        String story = "# Story\n\n## Status\n\nImplemented, waiting for review.\n\n" + paragraphs(400)
                + "\nThe ledger reconciliation was delivered in the second release.\n";
        write("docs/story.md", story);

        var content = enrich(List.of("docs/story.md"), 12_000, "docs/story.md").get("docs/story.md");

        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED, content.status());
        assertEquals("REQUESTED_FILE_PARTIAL", content.reason());
        assertTrue(content.text().length() >= 11_400, "delivered " + content.text().length());
        assertTrue(content.text().length() <= 12_000);
        assertTrue(content.text().contains("Implemented, waiting for review."));
        assertTrue(content.text().contains("was delivered in the second release"));
        assertExactRanges(story, content);
    }

    @Test
    void sharesTheCeilingAndPassesOnWhatASmallFileLeaves() throws IOException {
        String small = "# Report\n\nImplemented.\n";
        write("docs/0001/report.md", small);
        write("docs/0001/story.md", paragraphs(400));
        write("docs/0001/plan.md", paragraphs(400));

        var delivered = enrich(List.of("docs/0001"), 12_000,
                "docs/0001/report.md", "docs/0001/story.md", "docs/0001/plan.md");

        assertEquals(RepositoryEvidenceContent.Status.COMPLETE, delivered.get("docs/0001/report.md").status());
        assertEquals(small, delivered.get("docs/0001/report.md").text());
        int story = delivered.get("docs/0001/story.md").text().length();
        int plan = delivered.get("docs/0001/plan.md").text().length();
        assertTrue(story > 5_500 && plan > 5_500, story + " / " + plan);
        assertTrue(small.length() + story + plan <= 12_000);
    }

    @Test
    void deliversAFileWithoutSupportedUnitsWholeOrAsWholeLines() throws IOException {
        String script = IntStream.range(0, 400).mapToObj(line -> "value_" + line + " = " + line)
                .collect(Collectors.joining("\n"));
        write("bench.py", script);
        write("run.py", "print('run')\n");

        var delivered = enrich(List.of("bench.py", "run.py"), 2_000, "bench.py", "run.py");

        assertEquals(RepositoryEvidenceContent.Status.COMPLETE, delivered.get("run.py").status());
        var partial = delivered.get("bench.py");
        assertEquals(RepositoryEvidenceContent.Status.TRUNCATED, partial.status());
        assertTrue(partial.text().length() > 1_900 && partial.text().length() <= 2_000);
        assertExactRanges(script, partial);
    }

    @Test
    void staysWithinTheTokenBudgetAndRepeatsTheSameRanges() throws IOException {
        write("docs/story.md", paragraphs(400));
        write("bench.py", paragraphs(400));

        var first = result(List.of("docs/story.md", "bench.py"), 12_000, 2_000,
                "docs/story.md", "bench.py");
        var second = result(List.of("docs/story.md", "bench.py"), 12_000, 2_000,
                "docs/story.md", "bench.py");

        assertTrue(first.selection().usedTokens() <= 2_000);
        assertTrue(first.selection().selected().stream()
                .allMatch(item -> item.content().text() != null && !item.content().text().isEmpty()));
        assertEquals(first.selection().selected().stream().map(item -> item.content().passage()).toList(),
                second.selection().selected().stream().map(item -> item.content().passage()).toList());
    }

    @Test
    void agentRunsSpendNothingOnFilesThatWereNotRequested() throws IOException {
        write("docs/story.md", paragraphs(400));
        write("docs/other.md", paragraphs(400));
        String[] paths = {"docs/other.md", "docs/story.md"};

        var agent = RequestedFilesOnly.during(() -> result(List.of("docs/story.md"), 12_000, 12_000, paths));
        var others = result(List.of("docs/story.md"), 12_000, 12_000, paths);

        assertNull(agent.selection().selected().get(0).content());
        assertTrue(agent.selection().selected().get(1).content().text().length() >= 11_400);
        assertNotNull(others.selection().selected().get(0).content());
        assertFalse(RequestedFilesOnly.active());
    }

    private static String paragraphs(int count) {
        return IntStream.range(0, count)
                .mapToObj(index -> "Background sentence number " + index + " about unrelated matters.")
                .collect(Collectors.joining("\n\n"));
    }

    private static void assertExactRanges(String source, RepositoryEvidenceContent content) {
        String[] lines = source.split("\\R", -1);
        int previousEnd = 0;
        for (var segment : content.passage().segments()) {
            assertTrue(segment.startLine() > previousEnd);
            previousEnd = segment.endLine();
            assertEquals(String.join("\n", Arrays.copyOfRange(lines, segment.startLine() - 1, segment.endLine())),
                    content.text().substring(segment.textStartOffset(), segment.textEndOffset()));
        }
    }

    private void write(String path, String text) throws IOException {
        Path file = workspacePath.resolve(path);
        Files.createDirectories(file.getParent());
        Files.writeString(file, text);
    }

    private Map<String, RepositoryEvidenceContent> enrich(List<String> requested, int ceiling, String... paths) {
        return result(requested, ceiling, 12_000, paths).selection().selected().stream()
                .peek(item -> assertNotNull(item.content()))
                .collect(Collectors.toMap(item -> item.provenance().originatingFile(), RepositoryEvidence::content));
    }

    private SelectedFileContentEnricher.EnrichmentResult result(
            List<String> requested, int ceiling, int tokens, String... paths) {
        RepositoryContentPolicy policy = new RepositoryContentPolicy();
        policy.setMaxTotalCharacters(ceiling);
        SourceRepository sources = mock(SourceRepository.class);
        WorkspaceManager workspaces = mock(WorkspaceManager.class);
        Source source = mock(Source.class);
        when(sources.findByIdAndProject_IdAndActiveTrue(sourceId, projectId)).thenReturn(Optional.of(source));
        when(workspaces.synchronize(any(), any())).thenReturn(
                new SynchronizedWorkspace(sourceId, workspacePath, "abc123"));
        var enricher = new SelectedFileContentEnricher(policy, new SelectedContentAllocationPolicy(),
                new SecureRepositoryContentReader(new CollectorLimits()), sources, workspaces);
        var context = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "DevLog", "devlog", null, ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(), AnalysisType.ARCHITECTURE_REVIEW,
                        "story", "v1", AnalysisStatus.IN_PROGRESS, Instant.EPOCH, null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of());
        var request = new ContextRequest(context,
                new IntentDefinition("fixture", "v1", QUESTION, List.of(), List.of(), Map.of(), "prompt"),
                new UserGuidance(QUESTION, null, null, null, null, requested), List.of(), null,
                new RepositoryContext.ContextBudget(60, 500, 20, tokens), null, QUESTION);
        List<RepositoryEvidence> selected = new ArrayList<>();
        for (String path : paths) selected.add(evidence(path));
        var decisions = selected.stream().map(value -> new RepositoryContext.SelectionDecision(
                value.reference(), true, "SELECTED_BY_REQUESTED_FILE", 0, value.estimatedTokens())).toList();
        return enricher.enrich(request, new EvidenceSelector.SelectionResult(selected, decisions,
                selected.stream().mapToInt(RepositoryEvidence::estimatedTokens).sum()));
    }

    private RepositoryEvidence evidence(String path) {
        return new RepositoryEvidence(RepositoryContextLayer.RELATED_SOURCE_CODE,
                path.contains("other") ? "SOURCE_FILE" : "CONFIG_FILE",
                "file:" + path, path, Instant.EPOCH,
                new EvidenceScore("test", Map.of(), Map.of(), 50, List.of(), new EvidenceScore.MatchStrength(0, 0)),
                List.of(), new RepositoryEvidence.EvidenceProvenance(
                        "REPOSITORY_STRUCTURE", sourceId.toString(), path, "structure:" + path),
                Map.of("resolvedRevision", "abc123"), 10, List.of());
    }
}
