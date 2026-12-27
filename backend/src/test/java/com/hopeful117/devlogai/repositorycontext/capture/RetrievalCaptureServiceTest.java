package com.hopeful117.devlogai.repositorycontext.capture;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class RetrievalCaptureServiceTest {

    private final ObjectMapper objectMapper = new ObjectMapper();

    @TempDir
    Path tempDir;

    private RetrievalCaptureService buildService(boolean enabled, Path outputDir) {
        return buildService(enabled, false, outputDir);
    }

    private RetrievalCaptureService buildService(boolean enabled, boolean semanticEnabled, Path outputDir) {
        RetrievalCaptureService service = new RetrievalCaptureService(objectMapper);
        ReflectionTestUtils.setField(service, "enabled", enabled);
        ReflectionTestUtils.setField(service, "semanticEnabled", semanticEnabled);
        ReflectionTestUtils.setField(service, "outputDir", outputDir.toString());
        return service;
    }

    // --- disabled flag ---

    @Test
    void disabled_flag_no_file_written() throws IOException {
        RetrievalCaptureService service = buildService(false, tempDir);

        service.capture("What is the architecture?", "devlog-ai", "rev-001",
                minimalContext(List.of()), List.of(), 100L);

        assertThat(Files.list(tempDir)).isEmpty();
    }

    // --- enabled writes valid json ---

    @Test
    void enabled_writes_json_with_required_fields() throws IOException {
        RetrievalCaptureService service = buildService(true, tempDir);
        RepositoryEvidence candidate = candidateEvidence("doc:ADR-067@rev-001", "STRUCTURAL");

        service.capture("What is the architecture?", "devlog-ai", "rev-001",
                minimalContext(List.of()), List.of(candidate), 250L);

        List<Path> files = Files.list(tempDir).toList();
        assertThat(files).hasSize(1);

        String json = Files.readString(files.getFirst());
        assertThat(json).contains(RetrievalCaptureService.PROTOCOL_VERSION);
        assertThat(json).contains("devlog-ai");
        assertThat(json).contains("rev-001");
        assertThat(json).contains("What is the architecture?");
    }

    @Test
    void enabled_candidate_count_matches_ranked_list_size() throws IOException {
        RetrievalCaptureService service = buildService(true, tempDir);
        List<RepositoryEvidence> ranked = List.of(
                candidateEvidence("ref:a@rev", "STRUCTURAL"),
                candidateEvidence("ref:b@rev", "SEMANTIC_RETRIEVAL")
        );

        service.capture("query", "proj", "rev", minimalContext(List.of()), ranked, 50L);

        String json = Files.readString(Files.list(tempDir).findFirst().orElseThrow());
        assertThat(json).contains("\"candidateCount\":2");
    }

    @Test
    void condition_is_lexical_control_when_semantic_disabled() throws IOException {
        RetrievalCaptureService service = buildService(true, false, tempDir);
        service.capture("query", "proj", "rev", minimalContext(List.of()), List.of(), 10L);

        String json = Files.readString(Files.list(tempDir).findFirst().orElseThrow());
        assertThat(json).contains("\"condition\":\"LEXICAL_CONTROL\"");
    }

    @Test
    void condition_is_hybrid_experiment_when_semantic_enabled() throws IOException {
        RetrievalCaptureService service = buildService(true, true, tempDir);
        service.capture("query", "proj", "rev", minimalContext(List.of()), List.of(), 10L);

        String json = Files.readString(Files.list(tempDir).findFirst().orElseThrow());
        assertThat(json).contains("\"condition\":\"HYBRID_EXPERIMENT\"");
    }

    @Test
    void capture_failure_does_not_propagate() {
        RetrievalCaptureService service = buildService(true,
                Path.of("/dev/null/nonexistent/dir"));

        assertThatCode(() ->
                service.capture("q", "p", "r", minimalContext(List.of()), List.of(), 10L)
        ).doesNotThrowAnyException();
    }

    // --- Story 0272 D2: protocol v2 with an ADR discovery trace ---

    @Test
    void adrTraceWritesProtocolV2WithRankingsWarningsAndNoText() throws IOException {
        RetrievalCaptureService service = buildService(true, tempDir);
        ReflectionTestUtils.setField(service, "adrSemanticEnabled", true);
        RepositoryContext ctx = minimalContext(List.of());
        when(ctx.warnings()).thenReturn(List.of("REPOSITORY_CONTEXT_BUDGET_APPLIED",
                "ADR_LEXICAL_DISCOVERY_OMITTED:ADR_INDEX_BUILD_TIMEOUT"));
        var trace = new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace(
                List.of("docs/decisions/ADR-080.md"),
                List.of(new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.SemanticHit(
                        "docs/decisions/ADR-010.md", 0.21)),
                List.of("docs/decisions/ADR-010.md", "docs/decisions/ADR-080.md"),
                List.of("docs/decisions/ADR-010.md"));

        service.capture("Which ADR governs throttling?", "devlog-ai", "rev-002", ctx, List.of(), 40L, trace);

        var json = objectMapper.readTree(Files.readString(Files.list(tempDir).findFirst().orElseThrow()));
        assertThat(json.get("protocolVersion").asText()).isEqualTo("story-0272-adr-capture/v2");
        assertThat(json.get("question").asText()).isEqualTo("Which ADR governs throttling?");
        assertThat(json.get("condition").asText()).isEqualTo("HYBRID_EXPERIMENT");
        assertThat(json.get("adrDiscovery").get("lexical").get(0).asText()).isEqualTo("docs/decisions/ADR-080.md");
        assertThat(json.get("adrDiscovery").get("semantic").get(0).get("distance").asDouble()).isEqualTo(0.21);
        assertThat(json.get("adrDiscovery").get("admitted")).hasSize(1);
        assertThat(json.get("adrWarnings")).hasSize(1);
        assertThat(json.get("adrWarnings").get(0).asText()).startsWith("ADR_LEXICAL_DISCOVERY_OMITTED");
        assertThat(json.toString()).doesNotContain("\"text\"").doesNotContain("\"content\"");
    }

    @Test
    void storyExcerptTraceFieldsAreCapturedWithoutText() throws IOException {  // Story 0276 D4, AC6
        RetrievalCaptureService service = buildService(true, tempDir);
        ReflectionTestUtils.setField(service, "adrSemanticEnabled", true);
        RepositoryContext ctx = minimalContext(List.of());
        String adr = "docs/decisions/ADR-080.md";
        var trace = new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace(
                List.of(), List.of(new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.SemanticHit(
                        adr, 0.21, List.of(new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.ChunkTrace(7, 0.21, 15011, 19900)))),
                List.of(adr), List.of(adr), java.util.Map.of(adr, "ADMITTED_EXCERPT"), false, List.of(), true,
                java.util.Map.of(adr, 5000),
                java.util.Map.of(adr, List.of(new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange(0, 300),
                        new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange(15292, 19900))));

        service.capture("Why are documents cut into pieces?", "devlog-ai", "rev-003", ctx, List.of(), 40L, trace);

        var json = objectMapper.readTree(Files.readString(Files.list(tempDir).findFirst().orElseThrow()));
        var discovery = json.get("adrDiscovery");
        assertThat(discovery.get("semantic").get(0).get("chunks").get(0).get("ordinal").asInt()).isEqualTo(7);
        assertThat(discovery.get("semantic").get(0).get("chunks").get(0).get("start").asInt()).isEqualTo(15011);  // Story 0277 D3
        assertThat(discovery.get("shares").get(adr).asInt()).isEqualTo(5000);
        assertThat(discovery.get("excerpts").get(adr).get(1).get("start").asInt()).isEqualTo(15292);
        assertThat(discovery.get("admissions").get(adr).asText()).isEqualTo("ADMITTED_EXCERPT");
        assertThat(json.toString()).doesNotContain("\"text\"").doesNotContain("\"content\"");
    }

    @Test
    void storyTraceIsOptionalAndContainsNoText() throws IOException {  // Story 0311
        RetrievalCaptureService service = buildService(true, tempDir);
        String path = "docs/stories/0001-a/story.md";
        var adr = new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace(
                List.of(), List.of(), List.of(), List.of());
        var story = new com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace(List.of(path), List.of(path),
                java.util.Map.of(path, "ADMITTED_EXCERPT"), java.util.Map.of(path, "REGISTERED"),
                java.util.Map.of(path, List.of(
                        new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace.CharRange(0, 300))),
                null, null, null, null);

        service.capture("q", "p", "r", minimalContext(List.of()), List.of(), 1L, adr, story);
        String with = Files.readString(Files.list(tempDir).findFirst().orElseThrow());
        Files.delete(Files.list(tempDir).findFirst().orElseThrow());
        service.capture("q", "p", "r", minimalContext(List.of()), List.of(), 1L, adr);
        String without = Files.readString(Files.list(tempDir).findFirst().orElseThrow());

        var discovery = objectMapper.readTree(with).get("storyDiscovery");
        assertThat(discovery.get("admissions").get(path).asText()).isEqualTo("ADMITTED_EXCERPT");
        assertThat(discovery.get("registryStatuses").get(path).asText()).isEqualTo("REGISTERED");
        assertThat(with).doesNotContain("\"text\"").doesNotContain("\"content\"");
        assertThat(without).doesNotContain("storyDiscovery");
        assertThat(discovery.has("semantic")).isFalse();  // Story 0313: absent while the channel is off
        assertThat(discovery.has("semanticFirst")).isFalse();
        assertThat(discovery.has("withheld")).isFalse();  // Story 0315: absent while the rule is off
    }

    @Test
    void adrFlagOffGivesLexicalControlCondition() throws IOException {
        RetrievalCaptureService service = buildService(true, true, tempDir);  // project-wide flag on
        RepositoryContext ctx = minimalContext(List.of());
        when(ctx.warnings()).thenReturn(List.of());
        service.capture("q", "p", "r", ctx, List.of(), 1L,
                new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace(
                        List.of(), List.of(), List.of(), List.of()));

        var json = objectMapper.readTree(Files.readString(Files.list(tempDir).findFirst().orElseThrow()));
        assertThat(json.get("condition").asText()).isEqualTo("LEXICAL_CONTROL");
    }

    @Test
    void withoutTraceTheV1ProtocolIsUnchanged() throws IOException {
        RetrievalCaptureService service = buildService(true, tempDir);
        service.capture("q", "p", "r", minimalContext(List.of()), List.of(), 1L, null);

        var json = objectMapper.readTree(Files.readString(Files.list(tempDir).findFirst().orElseThrow()));
        assertThat(json.get("protocolVersion").asText()).isEqualTo("story-0206-live-capture/v1");
        assertThat(json.has("adrDiscovery")).isFalse();
    }

    @Test
    void disabledCaptureIgnoresTheTrace() throws IOException {
        buildService(false, tempDir).capture("q", "p", "r", minimalContext(List.of()), List.of(), 1L,
                new com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace(
                        List.of("docs/decisions/ADR-001.md"), List.of(), List.of(), List.of()));
        assertThat(Files.list(tempDir)).isEmpty();
    }

    // --- helpers ---

    private RepositoryContext minimalContext(List<RepositoryEvidence> selected) {
        RepositoryContext ctx = mock(RepositoryContext.class);
        when(ctx.evidence()).thenReturn(selected);
        when(ctx.selectionDecisions()).thenReturn(List.of());
        when(ctx.candidateCount()).thenReturn(selected.size());
        when(ctx.usedTokens()).thenReturn(0);
        when(ctx.truncated()).thenReturn(false);
        when(ctx.contextDigest()).thenReturn("test-digest");
        return ctx;
    }

    @SuppressWarnings("unchecked")
    private RepositoryEvidence candidateEvidence(String reference, String sourceType) {
        RepositoryEvidence evidence = mock(RepositoryEvidence.class);
        when(evidence.reference()).thenReturn(reference);
        when(evidence.kind()).thenReturn("ADR_DOCUMENT");
        when(evidence.relevanceScore()).thenReturn(80);
        when(evidence.estimatedTokens()).thenReturn(100);
        RepositoryEvidence.EvidenceProvenance provenance =
                mock(RepositoryEvidence.EvidenceProvenance.class);
        when(provenance.sourceType()).thenReturn(sourceType);
        when(evidence.provenance()).thenReturn(provenance);
        when(evidence.extractionMetadata()).thenReturn(Map.of("trustTier", "HUMAN_AUTHORED"));
        return evidence;
    }
}
