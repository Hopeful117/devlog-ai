package hopefull117.devlogai_mcp.mcp_server.tool;

import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringEvidence;
import org.springframework.lang.Nullable;
import org.springframework.web.client.RestClientResponseException;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ObjectNode;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Transport-only projection; no selection, ranking, or trust decisions are made here. */
final class DocumentaryContextDelivery {
    private final ObjectMapper mapper;

    DocumentaryContextDelivery(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    String serialize(DocumentaryEngineeringContext response) {
        return serialize(response, List.of());
    }

    /** @param requestedFiles the caller's own explicit files, reported back with their delivery outcome */
    String serialize(DocumentaryEngineeringContext response, @Nullable List<String> requestedFiles) {
        var context = response.context();
        if (context.metadata() == null || context.project().id() == null || context.evidence() == null
                || context.sections() == null || context.metadata().freshness() == null) {
            return error("STRICT_CONTEXT_INCOMPLETE");
        }
        Map<String, EngineeringEvidence> available = new LinkedHashMap<>();
        for (var proof : context.evidence()) {
            if (proof.reference() == null || proof.reference().isBlank()) return error("STRICT_CONTEXT_INCOMPLETE");
            available.putIfAbsent(proof.reference(), proof);
        }

        ObjectNode root = mapper.valueToTree(response);
        ObjectNode payload = (ObjectNode) root.path("context");
        root.put("requestedMode", DocumentaryEngineeringContext.MODE);
        ObjectNode delivery = root.putObject("delivery");
        var report = new DocumentaryDeliveryReport(mapper, requestedFiles, available.values());
        var delivered = new LinkedHashMap<String, ObjectNode>();
        available.forEach((reference, proof) -> {
            if (usable(proof)) delivered.put(reference, mapper.valueToTree(proof));
        });
        int unusableCount = available.size() - delivered.size();
        String result = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, false);
        if (fits(result)) return withInventory(result, root, delivery, report, delivered);

        // Project notes and request echo are optional bulk, unlike revision, trust and coverage.
        ((ObjectNode) payload.path("project")).remove(List.of("notes", "description"));
        payload.remove(List.of("requestEcho", "intent"));
        delivered.clear();
        result = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, true);
        if (!fits(result)) {
            // An envelope that fits without the per-file report stays deliverable; the report says it is not exhaustive.
            report.dropRequestedFiles();
            result = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, true);
        }
        if (!fits(result)) return error("MINIMUM_RESPONSE_EXCEEDS_LIMIT");

        for (var proof : available.values()) {
            if (!usable(proof)) continue;
            ObjectNode item = mapper.valueToTree(proof);
            delivered.put(proof.reference(), item);
            String candidate = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, true);
            if (!fits(candidate) && proof.symbols() != null && hasPassage(proof)) {
                // Preserve passages and semantic qualifications verbatim. Symbols are a separate enrichment.
                item.remove("symbols");
                item.putArray("omittedFields").add("symbols");
                candidate = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, true);
            }
            if (!fits(candidate)) delivered.remove(proof.reference());
        }
        // The last attempt may have been rejected: restore the retained state before completing it.
        result = render(root, payload, delivery, report, response, delivered, available.size(), unusableCount, true);
        return withInventory(result, root, delivery, report, delivered);
    }

    /** Uses only the space evidence left over, so listing omissions never displaces a proof. */
    private String withInventory(String result, ObjectNode root, ObjectNode delivery,
                                 DocumentaryDeliveryReport report, Map<String, ObjectNode> delivered) {
        report.fillInventory(delivery, delivered, EngineeringContextTool.DEFAULT_MAX_CHARS - result.length());
        String completed = mapper.writeValueAsString(root);
        return fits(completed) ? completed : result;
    }

    private String render(ObjectNode root, ObjectNode payload, ObjectNode delivery,
                          DocumentaryDeliveryReport report, DocumentaryEngineeringContext response, Map<String, ObjectNode> delivered,
                          int available, int unusable, boolean reducedEnvelope) {
        var evidence = payload.putArray("evidence");
        delivered.values().forEach(evidence::add);
        var sections = payload.putArray("sections");
        for (var source : response.context().sections()) {
            var references = source.evidence().stream().map(EngineeringEvidence::reference)
                    .filter(delivered::containsKey).distinct().toList();
            if (references.isEmpty()) continue;
            var section = sections.addObject();
            section.put("name", source.name());
            section.put("trustTier", source.trustTier().name());
            section.put("rationale", source.rationale());
            var values = section.putArray("evidenceReferences");
            references.forEach(values::add);
        }
        long partial = delivered.values().stream().filter(item -> item.has("omittedFields")).count();
        int omitted = available - delivered.size();
        delivery.put("projectedCount", available);
        delivery.put("returnedCount", delivered.size());
        delivery.put("omittedCount", omitted);
        delivery.put("partialCount", partial);
        delivery.put("truncated", reducedEnvelope || omitted > unusable || partial > 0);
        delivery.put("usability", delivered.isEmpty() ? "NO_USABLE_EVIDENCE_DELIVERED" : "AVAILABLE");
        var reasons = delivery.putArray("reasons");
        if (available == 0) reasons.add("NO_PROOF_IN_CORE_PROJECTION");
        if (unusable > 0) reasons.add(DocumentaryDeliveryReport.INSUFFICIENT_CONTENT);
        if (reducedEnvelope) reasons.add("OPTIONAL_CONTEXT_FIELDS_OMITTED");
        if (omitted > unusable) reasons.add(DocumentaryDeliveryReport.PROOF_TOO_LARGE);
        if (partial > 0) reasons.add(DocumentaryDeliveryReport.ENRICHMENT_OMITTED);
        report.write(delivery, delivered);
        return mapper.writeValueAsString(root);
    }

    static boolean usable(EngineeringEvidence proof) {
        if (proof.trustTier() == null || proof.sourceType() == null || proof.sourceType().isBlank()) return false;
        if (hasPassage(proof)) return true;
        if (proof.symbols() != null && proof.symbols().declarations() != null
                && !proof.symbols().declarations().isEmpty()) return true;
        if (proof.kind() == null || proof.summary() == null || proof.summary().isBlank()
                || proof.summary().equals(proof.reference()) || proof.summary().equals(proof.originatingFile())) return false;
        if (canonicalStory(proof)) return true;
        return switch (proof.kind()) {
            case "FACT", "OBSERVATION", "INSIGHT", "DECISION", "ENGINEERING_EVENT", "COMMIT", "COMMIT_DIFF" -> true;
            default -> false;
        };
    }

    private static boolean canonicalStory(EngineeringEvidence proof) {
        if (!"ENGINEERING_STORY".equals(proof.kind())
                || !"CORE_KNOWLEDGE".equals(proof.sourceType())
                || proof.trustTier() != com.hopeful117.devlogai.contracts.engineeringcontext.TrustTier.HUMAN_AUTHORED
                || proof.extractionMetadata() == null
                || !"project-knowledge".equals(proof.extractionMetadata().get("collectorId"))
                || !"v2".equals(proof.extractionMetadata().get("collectorVersion"))) {
            return false;
        }
        try {
            String id = proof.identifier();
            if (!java.util.UUID.fromString(id).toString().equals(id)
                    || !("story:" + id).equals(proof.reference())) return false;
        } catch (RuntimeException invalidIdentity) {
            return false;
        }
        String status = proof.extractionMetadata().get("status");
        if (status == null || !List.of("REGISTERED", "IN_PROGRESS", "COMPLETED").contains(status)) return false;
        String targetCommit = proof.extractionMetadata().get("targetCommit");
        return targetCommit == null || targetCommit.matches("[0-9a-fA-F]{40}");
    }

    static boolean hasPassage(EngineeringEvidence proof) {
        return proof.content() != null && proof.content().text() != null && !proof.content().text().isBlank();
    }

    private static boolean fits(String json) {
        return json.length() <= EngineeringContextTool.DEFAULT_MAX_CHARS;
    }

    static String upstreamError(RestClientResponseException failure, ObjectMapper mapper) {
        String code = switch (failure.getStatusCode().value()) {
            case 400 -> "INVALID_DOCUMENTARY_REQUEST";
            case 401 -> "UNAUTHENTICATED";
            case 403 -> "FORBIDDEN";
            case 404, 405 -> "STRICT_ROUTE_OR_PROJECT_UNAVAILABLE";
            default -> "STRICT_LOOKUP_UNAVAILABLE";
        };
        // Only forward recognized, bounded error codes; never copy arbitrary upstream text.
        try {
            String upstream = mapper.readTree(failure.getResponseBodyAsString()).path("code").asText();
            if ("SOURCE_REVISION_UNAVAILABLE".equals(upstream) || "AMBIGUOUS_SOURCE".equals(upstream)
                    || "SOURCE_UNAVAILABLE".equals(upstream)) code = upstream;
        } catch (RuntimeException ignored) {
            // Older or incompatible servers can return HTML or no body.
        }
        return error(code);
    }

    static String error(String code) {
        return "{\"error\":{\"code\":\"" + code + "\"}}";
    }
}
