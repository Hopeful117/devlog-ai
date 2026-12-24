package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.ContextRequestEcho;
import com.hopeful117.devlogai.contracts.engineeringcontext.ContextSection;
import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextFreshness;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextMetadata;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidence;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidenceContent;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidenceSymbols;
import com.hopeful117.devlogai.contracts.engineeringcontext.TrustTier;
import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogDocumentaryContextClient;
import hopefull117.devlogai_mcp.mcp_server.client.DevlogProjectContextClient;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.IntStream;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

/** The strict response tells the caller what happened to each file it explicitly requested. */
class DocumentaryDeliveryReportTest {
    private static final int LIMIT = 25_000;
    private static final String SHA = "a".repeat(40);
    private static final String ADR = "docs/decisions/ADR-093.md";
    private static final String OTHER = "docs/decisions/ADR-088.md";
    private static final String PASSAGE = "preuve utile : «🧪» \"\\\"\n";
    private static final String OVERSIZED = PASSAGE.repeat(2_000);
    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void requestedDocumentOmittedForSizeIsNamedWhileALaterProofIsDelivered() {
        var result = lookup(List.of(ADR, OTHER), proof("adr:93", ADR, "COMPLETE", OVERSIZED),
                proof("adr:88", OTHER, "COMPLETE", PASSAGE));

        assertThat(result.at("/context/evidence").size()).isEqualTo(1);
        assertThat(result.at("/context/evidence/0/reference").asText()).isEqualTo("adr:88");
        assertThat(result.at("/delivery/requestedFiles/0/path").asText()).isEqualTo(ADR);
        assertThat(outcome(result, 0)).isEqualTo("OMITTED");
        assertThat(reasons(result, 0)).isEqualTo("[\"PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT\"]");
        assertThat(outcome(result, 1)).isEqualTo("REPRESENTED");
        assertThat(result.at("/delivery/omittedEvidence").size()).isEqualTo(1);
        assertThat(result.at("/delivery/omittedEvidence/0/reference").asText()).isEqualTo("adr:93");
        assertThat(result.at("/delivery/omittedEvidence/0/originatingFile").asText()).isEqualTo(ADR);
        assertThat(result.at("/delivery/omittedEvidence/0/reason").asText())
                .isEqualTo("PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT");
        assertReport(result, "EXHAUSTIVE", 0, 0);
    }

    @Test
    void representedDocumentsNeverClaimThatTheWholeDocumentWasDelivered() {
        // Core reports COMPLETE for a fully read file even when it projects only the located passages.
        var result = lookup(List.of(ADR, OTHER), proof("adr:93", ADR, "COMPLETE", PASSAGE),
                proof("adr:88", OTHER, "COMPLETE", PASSAGE));

        assertThat(outcome(result, 0)).isEqualTo("REPRESENTED");
        assertThat(outcome(result, 1)).isEqualTo("REPRESENTED");
        assertThat(reasons(result, 0)).isEqualTo("[]");
        assertThat(result.at("/delivery/report/wholeDocumentDelivery").asText()).isEqualTo("NOT_ESTABLISHED");
        assertThat(result.at("/delivery/omittedEvidence").size()).isZero();
        assertReport(result, "EXHAUSTIVE", 0, 0);
    }

    @Test
    void unusableProofIsDistinctFromAFileAbsentFromTheProjection() {
        var result = lookup(List.of(ADR, "docs/absent.md"), proof("adr:93", ADR, "SKIPPED", null));

        assertThat(outcome(result, 0)).isEqualTo("OMITTED");
        assertThat(reasons(result, 0)).isEqualTo("[\"INSUFFICIENT_PROOF_CONTENT\"]");
        assertThat(result.at("/delivery/omittedEvidence/0/reason").asText()).isEqualTo("INSUFFICIENT_PROOF_CONTENT");
        assertThat(result.at("/delivery/requestedFiles/1/path").asText()).isEqualTo("docs/absent.md");
        assertThat(outcome(result, 1)).isEqualTo("NOT_IN_CORE_PROJECTION");
        assertThat(reasons(result, 1)).isEqualTo("[]");
        assertThat(result.at("/delivery/requestedFiles/1/projectedCount").asInt()).isZero();
        // An absent file is not projected evidence: existing counters do not move.
        assertThat(result.at("/delivery/projectedCount").asInt()).isEqualTo(1);
        assertThat(result.at("/delivery/omittedCount").asInt()).isEqualTo(1);
    }

    @Test
    void severalProofsOfOneDocumentAreAggregatedWithoutHidingALostOne() {
        var result = lookup(List.of(ADR), proof("adr:93#1", ADR, "COMPLETE", PASSAGE),
                proof("adr:93#2", ADR, "COMPLETE", OVERSIZED), proof("adr:93#3", ADR, "COMPLETE", PASSAGE));

        assertThat(outcome(result, 0)).isEqualTo("PARTIALLY_REPRESENTED");
        assertThat(reasons(result, 0)).isEqualTo("[\"PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT\"]");
        assertThat(result.at("/delivery/requestedFiles/0/projectedCount").asInt()).isEqualTo(3);
        assertThat(result.at("/delivery/requestedFiles/0/returnedCount").asInt()).isEqualTo(2);
    }

    @Test
    void duplicateReferencesAndEquivalentRequestedPathsAreReportedOnce() {
        var item = proof("adr:93", ADR, "COMPLETE", PASSAGE);
        var result = lookup(Arrays.asList(ADR, " " + ADR + " ", "./" + ADR, ADR.replace('/', '\\'), "", null),
                item, item);

        assertThat(result.at("/delivery/requestedFiles").size()).isEqualTo(1);
        assertThat(result.at("/delivery/requestedFiles/0/projectedCount").asInt()).isEqualTo(1);
        assertThat(result.at("/delivery/requestedFiles/0/returnedCount").asInt()).isEqualTo(1);
        assertThat(outcome(result, 0)).isEqualTo("REPRESENTED");
    }

    @Test
    void truncatedPassageMetadataOnlyAndOmittedEnrichmentAreDifferentOutcomes() {
        var symbols = new EngineeringEvidenceSymbols("AVAILABLE", false, 0, 0, "s".repeat(26_000), "1", SHA,
                List.of());
        var enriched = new EngineeringEvidence("SOURCE_FILE", "RELATED_SOURCE_CODE", "Enriched", "REPOSITORY",
                "src/A.java", "a", "file:a", 99, "SELECTED", null, List.of(), Map.of(),
                new EngineeringEvidenceContent("COMPLETE", PASSAGE, null, SHA), symbols, null,
                TrustTier.TECHNICAL_EVIDENCE);
        var metadataOnly = new EngineeringEvidence("COMMIT", "RECENT_ACTIVITY", "A useful commit summary", "GIT",
                "docs/history.md", "c", "commit:c", 99, "SELECTED", null, List.of(), Map.of(),
                null, null, null, TrustTier.TECHNICAL_EVIDENCE);
        var result = lookup(List.of(ADR, "src/A.java", "docs/history.md"),
                proof("adr:93", ADR, "TRUNCATED", PASSAGE), enriched, metadataOnly);

        assertThat(outcome(result, 0)).isEqualTo("PARTIALLY_REPRESENTED");
        assertThat(reasons(result, 0)).isEqualTo("[\"CORE_CONTENT_TRUNCATED\"]");
        assertThat(outcome(result, 1)).isEqualTo("REPRESENTED");
        assertThat(reasons(result, 1)).isEqualTo("[\"OPTIONAL_PROOF_ENRICHMENT_OMITTED\"]");
        assertThat(result.at("/delivery/partialCount").asInt()).isEqualTo(1);
        assertThat(outcome(result, 2)).isEqualTo("PARTIALLY_REPRESENTED");
        assertThat(reasons(result, 2)).isEqualTo("[\"DOCUMENT_TEXT_NOT_DELIVERED\"]");
    }

    @Test
    void duplicateBodySuppressedByCoreDoesNotDegradeADeliveredDocument() {
        var suppressed = new EngineeringEvidence("CONFIG_FILE", "PROJECT_STRUCTURE", ADR, "REPOSITORY", ADR, "dup",
                "file:adr93", 90, "SELECTED", null, List.of(), Map.of(),
                new EngineeringEvidenceContent("SKIPPED", null, "DUPLICATE_CANONICAL_CONTENT", SHA),
                null, null, TrustTier.TECHNICAL_EVIDENCE);
        var delivered = lookup(List.of(ADR), proof("adr:93", ADR, "COMPLETE", PASSAGE), suppressed);
        assertThat(outcome(delivered, 0)).isEqualTo("REPRESENTED");
        assertThat(reasons(delivered, 0)).isEqualTo("[\"INSUFFICIENT_PROOF_CONTENT\"]");

        // The duplicate must not excuse the canonical body that was lost.
        var lost = lookup(List.of(ADR), proof("adr:93", ADR, "COMPLETE", OVERSIZED), suppressed);
        assertThat(outcome(lost, 0)).isEqualTo("OMITTED");
        assertThat(reasons(lost, 0))
                .isEqualTo("[\"PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT\",\"INSUFFICIENT_PROOF_CONTENT\"]");
    }

    @Test
    void requestedDirectoryNeverImpliesThatEveryDescendantWasDelivered() {
        var result = lookup(List.of("docs/decisions/", "docs/dec"), proof("adr:93", ADR, "COMPLETE", PASSAGE));

        assertThat(outcome(result, 0)).isEqualTo("PARTIALLY_REPRESENTED");
        assertThat(reasons(result, 0)).isEqualTo("[\"DIRECTORY_COVERAGE_NOT_ESTABLISHED\"]");
        assertThat(outcome(result, 1)).isEqualTo("NOT_IN_CORE_PROJECTION");
    }

    @Test
    void largeInventoriesStayBoundedAndDeclareThatTheyAreNotExhaustive() {
        var evidence = new ArrayList<EngineeringEvidence>();
        evidence.add(proof("useful", OTHER, "COMPLETE", PASSAGE));
        IntStream.range(0, 400).forEach(i -> evidence.add(
                proof("pointer:«🧪»\"\\" + i + "x".repeat(60), "docs/é\"" + i + ".md", "SKIPPED", null)));
        var files = new ArrayList<String>();
        IntStream.range(0, 400).forEach(i -> files.add("docs/requested-«🧪»\"" + i + ".md"));
        files.add(1, "docs/" + "y".repeat(30_000));

        var result = lookup(files, evidence.toArray(EngineeringEvidence[]::new));

        int listedFiles = result.at("/delivery/requestedFiles").size();
        int listedOmissions = result.at("/delivery/omittedEvidence").size();
        assertThat(result.at("/context/evidence/0/reference").asText()).isEqualTo("useful");
        assertThat(listedFiles).isBetween(10, 400);
        assertThat(listedOmissions).isBetween(10, 399);
        assertThat(result.at("/delivery/omittedCount").asInt()).isEqualTo(400);
        assertReport(result, "NOT_EXHAUSTIVE", 401 - listedFiles, 400 - listedOmissions);
    }

    @Test
    void omittedProofsOfRequestedFilesAreListedBeforeOthers() {
        var evidence = new ArrayList<EngineeringEvidence>();
        IntStream.range(0, 400).forEach(i -> evidence.add(
                proof("pointer:" + i + "x".repeat(60), "docs/" + i + ".md", "SKIPPED", null)));
        evidence.add(proof("adr:93", ADR, "SKIPPED", null));

        var result = lookup(List.of(ADR), evidence.toArray(EngineeringEvidence[]::new));

        assertThat(result.at("/delivery/omittedEvidence/0/reference").asText()).isEqualTo("adr:93");
        assertThat(result.at("/delivery/omittedEvidence/1/reference").asText()).startsWith("pointer:0x");
    }

    @Test
    void diagnosticsDoNotTurnAPreviouslyDeliverableEnvelopeIntoAnError() {
        // The mandatory warning leaves too little room for the per-file report, but the envelope itself fits.
        var response = response(List.of("w".repeat(23_000)), proof("adr:93", ADR, "COMPLETE", OVERSIZED));
        var files = IntStream.range(0, 40).mapToObj(i -> "docs/" + i + "z".repeat(60) + ".md").toList();
        var result = lookup(files, response);

        assertThat(result.has("error")).isFalse();
        assertThat(result.at("/delivery/requestedFiles").size()).isZero();
        assertThat(result.at("/delivery/report/coverage").asText()).isEqualTo("NOT_EXHAUSTIVE");
        assertThat(result.at("/delivery/report/unlistedRequestedFileCount").asInt()).isEqualTo(40);
    }

    @Test
    void inventoryNeverDisplacesEvidenceThatWouldOtherwiseBeDelivered() {
        var evidence = new ArrayList<EngineeringEvidence>();
        IntStream.range(0, 200).forEach(i -> evidence.add(
                proof("pointer:" + i + "x".repeat(60), "docs/" + i + ".md", "SKIPPED", null)));
        evidence.add(proof("large", ADR, "COMPLETE", "t".repeat(20_000)));

        var result = lookup(List.of(ADR), evidence.toArray(EngineeringEvidence[]::new));

        assertThat(result.at("/context/evidence/0/reference").asText()).isEqualTo("large");
        assertThat(result.at("/delivery/report/coverage").asText()).isEqualTo("NOT_EXHAUSTIVE");
        assertThat(result.at("/delivery/truncated").asBoolean()).isFalse();
    }

    @Test
    void existingMetadataOrderingAndCountersArePreserved() {
        var result = lookup(List.of(OTHER), proof("adr:93", ADR, "COMPLETE", PASSAGE),
                proof("adr:88", OTHER, "TRUNCATED", PASSAGE), proof("pointer", "docs/p.md", "SKIPPED", null));

        assertThat(result.at("/requestedRevision").asText()).isEqualTo(SHA);
        assertThat(result.at("/resolvedRevision").asText()).isEqualTo(SHA);
        assertThat(result.at("/context/metadata/selectedCount").asInt()).isEqualTo(60);
        assertThat(result.at("/context/metadata/contextDigest").asText()).isEqualTo("independent-fixture-digest");
        assertThat(result.at("/context/evidence/0/reference").asText()).isEqualTo("adr:93");
        assertThat(result.at("/context/evidence/1/reference").asText()).isEqualTo("adr:88");
        assertThat(result.at("/context/evidence/1/trustTier").asText()).isEqualTo("HUMAN_AUTHORED");
        assertThat(result.at("/context/evidence/1/content/text").asText()).isEqualTo(PASSAGE);
        assertThat(result.at("/context/evidence/1/content/revision").asText()).isEqualTo(SHA);
        assertThat(result.at("/delivery/projectedCount").asInt()).isEqualTo(3);
        assertThat(result.at("/delivery/returnedCount").asInt()).isEqualTo(2);
        assertThat(result.at("/delivery/omittedCount").asInt()).isEqualTo(1);
        assertThat(result.at("/delivery/partialCount").asInt()).isZero();
        assertThat(result.at("/delivery/truncated").asBoolean()).isFalse();
        assertThat(result.at("/delivery/usability").asText()).isEqualTo("AVAILABLE");
        assertThat(result.at("/delivery/reasons").toString()).isEqualTo("[\"INSUFFICIENT_PROOF_CONTENT\"]");
    }

    @Test
    void lookupWithoutRequestedFilesReportsNone() {
        var item = proof("adr:93", ADR, "COMPLETE", PASSAGE);
        for (List<String> files : Arrays.asList(null, List.<String>of())) {
            var result = lookup(files, item);
            assertThat(result.at("/delivery/requestedFiles").isArray()).isTrue();
            assertThat(result.at("/delivery/requestedFiles").size()).isZero();
            assertReport(result, "EXHAUSTIVE", 0, 0);
        }
    }

    @Test
    void absentFileIsReportedWithoutExistenceOrAuthorizationInformation() {
        var result = lookup(List.of("other-project/secret.md", "../../etc/passwd"),
                proof("adr:93", ADR, "COMPLETE", PASSAGE));

        for (int i = 0; i < 2; i++) {
            var entry = result.at("/delivery/requestedFiles/" + i);
            assertThat(entry.propertyNames()).containsExactlyInAnyOrder(
                    "path", "outcome", "projectedCount", "returnedCount", "reasons");
            assertThat(outcome(result, i)).isEqualTo("NOT_IN_CORE_PROJECTION");
            assertThat(reasons(result, i)).isEqualTo("[]");
        }
    }

    private String outcome(JsonNode result, int index) {
        return result.at("/delivery/requestedFiles/" + index + "/outcome").asText();
    }

    private String reasons(JsonNode result, int index) {
        return result.at("/delivery/requestedFiles/" + index + "/reasons").toString();
    }

    private void assertReport(JsonNode result, String coverage, int unlistedFiles, int unlistedOmissions) {
        assertThat(result.at("/delivery/report/coverage").asText()).isEqualTo(coverage);
        assertThat(result.at("/delivery/report/unlistedRequestedFileCount").asInt()).isEqualTo(unlistedFiles);
        assertThat(result.at("/delivery/report/unlistedOmittedEvidenceCount").asInt()).isEqualTo(unlistedOmissions);
    }

    private JsonNode lookup(List<String> files, EngineeringEvidence... evidence) {
        return lookup(files, response(List.of(), evidence));
    }

    /** Goes through the public tool, with only the HTTP client and the principal replaced. */
    private JsonNode lookup(List<String> files, DocumentaryEngineeringContext response) {
        var principals = mock(McpAuthenticatedPrincipalProvider.class);
        when(principals.currentPrincipal(null)).thenReturn(Optional.of(
                new McpAuthenticatedPrincipalProvider.McpPrincipal("human",
                        McpAuthenticatedPrincipalProvider.PrincipalKind.HUMAN, "test", "Bearer test", null)));
        var client = mock(DevlogDocumentaryContextClient.class);
        when(client.lookup(any(), any(), any(), any(), any(), any(), any(), any(), any())).thenReturn(response);
        var legacy = mock(DevlogProjectContextClient.class);
        String json = new EngineeringContextTool(legacy, mapper, principals, client).getDocumentaryEngineeringContext(
                "devlog-ai", "review", files, null, null, SHA, DocumentaryEngineeringContext.MODE, null);
        verifyNoInteractions(legacy);
        assertThat(json.length()).isLessThanOrEqualTo(LIMIT);
        return mapper.readTree(json);
    }

    private EngineeringEvidence proof(String reference, String path, String status, String text) {
        return new EngineeringEvidence("ADR_DOCUMENT", "DECISIONS", path, "REPOSITORY", path, reference, reference,
                99, "SELECTED", null, List.of(), Map.of(),
                new EngineeringEvidenceContent(status, text, null, SHA), null, null, TrustTier.HUMAN_AUTHORED);
    }

    private DocumentaryEngineeringContext response(List<String> warnings, EngineeringEvidence... evidence) {
        var items = List.of(evidence);
        var project = new ProjectContext(UUID.fromString("00000000-0000-0000-0000-000000000286"),
                "Fixture", "devlog-ai", "short", "ACTIVE", List.of());
        var metadata = new EngineeringContextMetadata(1279, 60, true, 6000, "independent-fixture-digest", warnings,
                new EngineeringContextFreshness("CURRENT", SHA, SHA, List.of()));
        return new DocumentaryEngineeringContext(DocumentaryEngineeringContext.Execution.STRICT, SHA, SHA,
                new EngineeringContext(project, "review", items, metadata,
                        List.of(new ContextSection("documents", TrustTier.HUMAN_AUTHORED, items, "Fixture")),
                        new ContextRequestEcho("devlog-ai", "review", List.of(), null)));
    }
}
