package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.ContextSection;
import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextFreshness;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContextMetadata;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidence;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidenceContent;
import com.hopeful117.devlogai.contracts.engineeringcontext.TrustTier;
import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

class DocumentaryContextDeliveryTest {
    private static final String SHA = "a".repeat(40);
    private static final String OLD_SHA = "b".repeat(40);
    private static final String PASSAGE = "preuve utile : «🧪» \"\\\"\n";
    private final ObjectMapper mapper = new ObjectMapper();
    private final DocumentaryContextDelivery delivery = new DocumentaryContextDelivery(mapper);

    @Test
    void oversizedFirstProofAndOptionalProjectFieldsDoNotBlockLaterUsefulEvidence() {
        var first = proof("first", PASSAGE, "indispensable ".repeat(2_000));
        var second = proof("second", PASSAGE, "Stated for this revision only.");
        var third = proof("third", PASSAGE, "Source excerpt; continuation omitted by Core.");
        var response = response("optional description ".repeat(2_000), List.of(first, second, third), List.of());
        String old = new EngineeringContextTool(null, mapper).boundedJson(mapper.writeValueAsString(response.context()));
        assertThat(mapper.readTree(old).at("/evidence").size()).isZero();
        assertThat(mapper.readTree(old).at("/sections").size()).isZero();

        String json = delivery.serialize(response);
        var result = mapper.readTree(json);
        assertThat(json.length()).isLessThanOrEqualTo(25_000);
        assertThat(result.at("/delivery/projectedCount").asInt()).isEqualTo(3);
        assertThat(result.at("/delivery/returnedCount").asInt()).isEqualTo(2);
        assertThat(result.at("/delivery/omittedCount").asInt()).isEqualTo(1);
        assertThat(result.at("/delivery/usability").asText()).isEqualTo("AVAILABLE");
        assertThat(result.at("/context/metadata/selectedCount").asInt()).isEqualTo(60);
        assertThat(result.at("/context/metadata/contextDigest").asText()).isEqualTo("independent-fixture-digest");
        assertThat(result.at("/context/metadata/freshness/contextRevision").asText()).isEqualTo(OLD_SHA);
        assertThat(result.at("/context/evidence/0/reference").asText()).isEqualTo("second");
        assertThat(result.at("/context/evidence/1/reference").asText()).isEqualTo("third");
        assertThat(result.at("/context/evidence/0/content/text").asText()).isEqualTo(PASSAGE);
        assertThat(result.at("/context/evidence/0/content/reason").asText()).isEqualTo("Stated for this revision only.");
        assertThat(result.at("/context/evidence/0/trustTier").asText()).isEqualTo("TECHNICAL_EVIDENCE");
        assertThat(result.at("/context/evidence/0/originatingFile").asText()).isEqualTo("docs/proof.md");
        assertThat(result.at("/context/sections/0/evidenceReferences").toString()).isEqualTo("[\"second\",\"third\"]");
        System.out.printf("Story 0286 oversized fixture: UTF-16=%d, delivered=2, omitted=1%n", json.length());
    }

    @Test
    void duplicateSectionOccurrencesDoNotChangeDeliveryCounts() {
        var item = proof("proof", PASSAGE, "Qualified.");
        String json = delivery.serialize(response("short", List.of(item, item), List.of()));
        var result = mapper.readTree(json);
        assertThat(result.at("/delivery/returnedCount").asInt()).isEqualTo(1);
        assertThat(result.at("/delivery/truncated").asBoolean()).isFalse();
        assertThat(result.at("/context/sections/0/evidenceReferences").size()).isEqualTo(1);
        assertThat(result.at("/context/evidence").size()).isEqualTo(1);
    }

    @Test
    void emptyProjectionInsufficientEvidenceAndOversizeHaveDistinctDiagnostics() {
        var cases = List.of(
                List.<EngineeringEvidence>of(),
                List.of(proof("pointer", "", "No excerpt")),
                List.of(proof("oversize", PASSAGE.repeat(2_000), "Qualified.")));
        var reasons = List.of("NO_PROOF_IN_CORE_PROJECTION", "INSUFFICIENT_PROOF_CONTENT",
                "PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT");
        for (int i = 0; i < cases.size(); i++) {
            String json = delivery.serialize(response("", cases.get(i), List.of()));
            var result = mapper.readTree(json);
            assertThat(json.length()).isLessThanOrEqualTo(25_000);
            assertThat(result.at("/delivery/usability").asText()).isEqualTo("NO_USABLE_EVIDENCE_DELIVERED");
            assertThat(result.at("/delivery/reasons").toString()).contains(reasons.get(i));
            assertThat(result.at("/delivery/omittedCount").asInt()).isEqualTo(cases.get(i).size());
        }
    }

    @Test
    void impossibleMandatoryEnvelopeReturnsStructuredBoundedError() {
        String json = delivery.serialize(response("", List.of(), List.of("warning ".repeat(4_000))));
        assertThat(mapper.readTree(json).at("/error/code").asText()).isEqualTo("MINIMUM_RESPONSE_EXCEEDS_LIMIT");
        assertThat(json.length()).isLessThan(200);
    }

    private EngineeringEvidence proof(String reference, String text, String qualification) {
        return new EngineeringEvidence("SOURCE_FILE", "RELATED_SOURCE_CODE", "docs/proof.md",
                "REPOSITORY", "docs/proof.md", reference, reference, 99, "SELECTED", null,
                List.of(), Map.of("qualification", qualification),
                new EngineeringEvidenceContent("TRUNCATED", text, qualification, SHA),
                null, null, TrustTier.TECHNICAL_EVIDENCE);
    }

    private DocumentaryEngineeringContext response(
            String description, List<EngineeringEvidence> evidence, List<String> warnings
    ) {
        var project = new ProjectContext(UUID.fromString("00000000-0000-0000-0000-000000000286"),
                "Fixture", "devlog-ai", description, "ACTIVE", List.of());
        var freshness = new EngineeringContextFreshness("STALE", SHA, OLD_SHA, List.of());
        var metadata = new EngineeringContextMetadata(1279, 60, true, 6000, "independent-fixture-digest",
                warnings, freshness);
        var section = new ContextSection("technical", TrustTier.TECHNICAL_EVIDENCE,
                new ArrayList<>(evidence), "Deterministic evidence");
        return new DocumentaryEngineeringContext(DocumentaryEngineeringContext.Execution.STRICT, SHA, SHA,
                new EngineeringContext(project, "review", evidence, metadata, List.of(section), null));
    }
}
