package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidence;
import org.springframework.lang.Nullable;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Accounts for the caller's explicit files and for projected proofs that were not returned.
 * Works only from the request and the projection Core authorized. A file missing from that
 * projection is an observation: it says nothing about existence, authorization or Core's reasons.
 */
final class DocumentaryDeliveryReport {
    static final String PROOF_TOO_LARGE = "PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT";
    static final String INSUFFICIENT_CONTENT = "INSUFFICIENT_PROOF_CONTENT";
    static final String ENRICHMENT_OMITTED = "OPTIONAL_PROOF_ENRICHMENT_OMITTED";

    /** Keeps the per-file summary from competing without limit with the evidence itself. */
    private static final int MAX_REQUESTED_FILES_CHARS = 6_000;
    /** Upper estimate of one serialized entry without its path. */
    private static final int ENTRY_OVERHEAD_CHARS = 350;

    private final ObjectMapper mapper;
    private final Collection<EngineeringEvidence> projected;
    /** Normalized path to the caller's own first spelling. */
    private final Map<String, String> requested = new LinkedHashMap<>();
    private final List<String> listed = new ArrayList<>();

    DocumentaryDeliveryReport(ObjectMapper mapper, @Nullable List<String> files,
                              Collection<EngineeringEvidence> projected) {
        this.mapper = mapper;
        this.projected = projected;
        if (files != null) {
            for (String file : files) {
                if (file == null || file.isBlank()) continue;
                requested.putIfAbsent(normalize(file), file.strip());
            }
        }
        int used = 0;
        for (var entry : requested.entrySet()) {
            int size = mapper.writeValueAsString(entry.getValue()).length() + ENTRY_OVERHEAD_CHARS;
            if (used + size > MAX_REQUESTED_FILES_CHARS) continue;
            used += size;
            listed.add(entry.getKey());
        }
    }

    /** Gives up the per-file summary when the mandatory envelope needs the space. */
    void dropRequestedFiles() {
        listed.clear();
    }

    /** Writes the per-file summary; the omission inventory starts empty and is filled last. */
    void write(ObjectNode delivery, Map<String, ObjectNode> delivered) {
        var files = delivery.putArray("requestedFiles");
        listed.forEach(path -> files.add(describe(path, delivered)));
        delivery.putArray("omittedEvidence");
        writeCoverage(delivery, projected.size() - delivered.size());
    }

    /** Lists as many omitted proofs as the remaining characters allow, requested files first. */
    void fillInventory(ObjectNode delivery, Map<String, ObjectNode> delivered, int remainingChars) {
        var omitted = projected.stream().filter(proof -> !delivered.containsKey(proof.reference())).toList();
        var ordered = new ArrayList<>(omitted.stream().filter(this::isRequested).toList());
        omitted.stream().filter(proof -> !isRequested(proof)).forEach(ordered::add);
        var inventory = delivery.putArray("omittedEvidence");
        int remaining = remainingChars;
        for (var proof : ordered) {
            ObjectNode item = JsonNodeFactory.instance.objectNode();
            item.put("reference", proof.reference());
            item.put("originatingFile", proof.originatingFile());
            item.put("reason", DocumentaryContextDelivery.usable(proof) ? PROOF_TOO_LARGE : INSUFFICIENT_CONTENT);
            int size = mapper.writeValueAsString(item).length() + 1;
            if (size > remaining) continue;
            remaining -= size;
            inventory.add(item);
        }
        writeCoverage(delivery, omitted.size() - inventory.size());
    }

    private void writeCoverage(ObjectNode delivery, int unlistedOmissions) {
        int unlistedFiles = requested.size() - listed.size();
        var report = delivery.putObject("report");
        report.put("coverage", unlistedFiles == 0 && unlistedOmissions == 0 ? "EXHAUSTIVE" : "NOT_EXHAUSTIVE");
        report.put("unlistedRequestedFileCount", unlistedFiles);
        report.put("unlistedOmittedEvidenceCount", unlistedOmissions);
        // Core reports COMPLETE for a file it finished reading, even when it projects only some passages.
        report.put("wholeDocumentDelivery", "NOT_ESTABLISHED");
    }

    private ObjectNode describe(String path, Map<String, ObjectNode> delivered) {
        int matched = 0;
        int returned = 0;
        boolean directory = false;
        boolean text = false;
        boolean truncated = false;
        boolean enrichmentOmitted = false;
        boolean tooLarge = false;
        boolean insufficient = false;
        boolean contentLost = false;
        for (var proof : projected) {
            if (!matches(path, proof)) continue;
            matched++;
            directory |= !path.equals(normalize(proof.originatingFile()));
            ObjectNode item = delivered.get(proof.reference());
            if (item != null) {
                returned++;
                text |= DocumentaryContextDelivery.hasPassage(proof);
                truncated |= proof.content() != null && "TRUNCATED".equals(proof.content().status());
                enrichmentOmitted |= item.has("omittedFields");
            } else if (DocumentaryContextDelivery.usable(proof)) {
                tooLarge = true;
            } else {
                insufficient = true;
                // Core projects the same body once under its canonical kind; its duplicate is not a loss.
                contentLost |= proof.content() == null
                        || !"DUPLICATE_CANONICAL_CONTENT".equals(proof.content().reason());
            }
        }

        var reasons = new ArrayList<String>();
        if (returned > 0 && truncated) reasons.add("CORE_CONTENT_TRUNCATED");
        if (returned > 0 && !text) reasons.add("DOCUMENT_TEXT_NOT_DELIVERED");
        if (returned > 0 && directory) reasons.add("DIRECTORY_COVERAGE_NOT_ESTABLISHED");
        if (tooLarge) reasons.add(PROOF_TOO_LARGE);
        boolean partial = !reasons.isEmpty() || contentLost;
        if (insufficient) reasons.add(INSUFFICIENT_CONTENT);
        if (enrichmentOmitted) reasons.add(ENRICHMENT_OMITTED);

        String outcome;
        if (matched == 0) outcome = "NOT_IN_CORE_PROJECTION";
        else if (returned == 0) outcome = "OMITTED";
        else outcome = partial ? "PARTIALLY_REPRESENTED" : "REPRESENTED";

        ObjectNode entry = JsonNodeFactory.instance.objectNode();
        entry.put("path", requested.get(path));
        entry.put("outcome", outcome);
        entry.put("projectedCount", matched);
        entry.put("returnedCount", returned);
        var values = entry.putArray("reasons");
        reasons.forEach(values::add);
        return entry;
    }

    private boolean isRequested(EngineeringEvidence proof) {
        return requested.keySet().stream().anyMatch(path -> matches(path, proof));
    }

    /** Same exact-or-descendant rule as Core's explicit file guidance. */
    private static boolean matches(String path, EngineeringEvidence proof) {
        if (proof.originatingFile() == null || proof.originatingFile().isBlank()) return false;
        String origin = normalize(proof.originatingFile());
        return origin.equals(path) || origin.startsWith(path + "/");
    }

    private static String normalize(String file) {
        String path = file.strip().replace('\\', '/');
        while (path.startsWith("./") && path.length() > 2) path = path.substring(2);
        while (path.endsWith("/") && path.length() > 1) path = path.substring(0, path.length() - 1);
        return path;
    }
}
