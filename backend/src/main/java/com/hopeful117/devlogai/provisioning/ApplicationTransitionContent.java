package com.hopeful117.devlogai.provisioning;

import tools.jackson.core.StreamReadFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.json.JsonMapper;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.HexFormat;

/**
 * ADR-093 D5: Core verification of the canonical application-transition content.
 *
 * <p>Core receives the exact canonical JSON body that the protected manager hashed. Core checks that the body
 * matches the authenticated hash, is strictly parsed and canonical, and binds the installation, the verified
 * successor continuity, the recorded source application identity, the destination identity, and the required
 * observations. Artifact provenance, artifact compatibility, and authenticated acquisition remain Operations
 * responsibilities; they are carried here only as digests and are not re-verified by Core.
 */
final class ApplicationTransitionContent {
    static final int SCHEMA_VERSION = 2;
    static final int MAX_CONTENT_LENGTH = 16_384;

    private static final Set<String> TOP_LEVEL = Set.of(
            "applicationTransition", "archiveSha256", "attestationBundleSha256", "candidateManifestSha256",
            "configurationObservationSha256", "installationId", "migrationFingerprint",
            "predecessorOperationsManifestSha256", "releaseManifestSha256", "runtimeObservationSha256",
            "schemaVersion", "source", "stateObservationSha256", "successorOperationsManifestSha256");
    private static final Set<String> APPLICATION = Set.of(
            "fromCandidateManifestSha256", "fromReleaseManifestSha256",
            "toCandidateManifestSha256", "toReleaseManifestSha256");
    private static final ObjectMapper MAPPER = JsonMapper.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .build();

    /** Verified continuity and identity facts that the transition content must bind. */
    record Expected(String installation, String predecessor, String successor, String candidate, String release,
                    String configurationSha256, String runtimeSha256, String stateSha256,
                    String fromCandidate, String fromRelease) {}

    private ApplicationTransitionContent() {}

    /** Verifies the content against its authenticated hash and the expected evidence; throws on any mismatch. */
    static void verify(String content, String authenticatedHash, Expected expected) {
        if (content == null || content.isEmpty() || content.length() > MAX_CONTENT_LENGTH
                || !content.chars().allMatch(c -> c >= 0x20 && c < 0x7f)) {
            throw blocked("Application transition content is missing or malformed.");
        }
        if (authenticatedHash == null || !sha256(content).equals(authenticatedHash)) {
            throw blocked("Application transition content does not match its authenticated hash.");
        }
        JsonNode root;
        try {
            root = MAPPER.readTree(content);
        } catch (RuntimeException exception) {
            throw blocked("Application transition content is malformed.");
        }
        if (root == null || !root.isObject() || !keysEqual(root, TOP_LEVEL)) {
            throw blocked("Application transition content has unsupported or missing fields.");
        }
        if (!canonical(root).equals(content)) {
            throw blocked("Application transition content is not in canonical form.");
        }
        if (root.get("schemaVersion").asInt(-1) != SCHEMA_VERSION || !root.get("schemaVersion").isInt()) {
            throw blocked("Application transition content uses an unsupported schema version.");
        }
        if (!expected.installation().equals(text(root, "installationId"))) {
            throw blocked("Application transition belongs to another installation.");
        }
        if (!expected.predecessor().equals(text(root, "predecessorOperationsManifestSha256"))
                || !expected.successor().equals(text(root, "successorOperationsManifestSha256"))) {
            throw blocked("Application transition does not bind the verified successor continuity.");
        }
        JsonNode application = root.get("applicationTransition");
        if (application == null || !application.isObject() || !keysEqual(application, APPLICATION)) {
            throw blocked("Application transition identity is missing or malformed.");
        }
        if (!expected.fromCandidate().equals(text(application, "fromCandidateManifestSha256"))
                || !expected.fromRelease().equals(text(application, "fromReleaseManifestSha256"))) {
            throw blocked("Application transition does not start from the recorded application identity.");
        }
        if (!expected.candidate().equals(text(application, "toCandidateManifestSha256"))
                || !expected.release().equals(text(application, "toReleaseManifestSha256"))
                || !expected.candidate().equals(text(root, "candidateManifestSha256"))
                || !expected.release().equals(text(root, "releaseManifestSha256"))) {
            throw blocked("Application transition does not bind the candidate and release identity.");
        }
        if (!expected.configurationSha256().equals(text(root, "configurationObservationSha256"))
                || !expected.runtimeSha256().equals(text(root, "runtimeObservationSha256"))
                || !expected.stateSha256().equals(text(root, "stateObservationSha256"))) {
            throw blocked("Application transition does not bind the required observations.");
        }
        requireHex(text(root, "migrationFingerprint"));
        requireHex(text(root, "archiveSha256"));
        JsonNode attestation = root.get("attestationBundleSha256");
        if (attestation == null || !(attestation.isNull() || attestation.isString())) {
            throw blocked("Application transition attestation evidence is malformed.");
        }
        if (!attestation.isNull()) {
            requireHex(attestation.asString());
        }
        JsonNode source = root.get("source");
        if (source == null || !source.isObject()) {
            throw blocked("Application transition source evidence is malformed.");
        }
    }

    /** Canonical JSON: sorted object keys, no whitespace, ASCII strings, integers, booleans and null only. */
    static String canonical(JsonNode node) {
        if (node.isObject()) {
            TreeMap<String, JsonNode> sorted = new TreeMap<>();
            for (Iterator<Map.Entry<String, JsonNode>> it = node.properties().iterator(); it.hasNext(); ) {
                Map.Entry<String, JsonNode> entry = it.next();
                sorted.put(entry.getKey(), entry.getValue());
            }
            StringBuilder builder = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<String, JsonNode> entry : sorted.entrySet()) {
                if (!first) {
                    builder.append(',');
                }
                first = false;
                builder.append(quote(entry.getKey())).append(':').append(canonical(entry.getValue()));
            }
            return builder.append('}').toString();
        }
        if (node.isArray()) {
            List<String> items = new ArrayList<>();
            for (JsonNode item : node) {
                items.add(canonical(item));
            }
            return "[" + String.join(",", items) + "]";
        }
        if (node.isString()) {
            return quote(node.asString());
        }
        if (node.isInt()) {
            return Integer.toString(node.asInt());
        }
        if (node.isBoolean()) {
            return Boolean.toString(node.asBoolean());
        }
        if (node.isNull()) {
            return "null";
        }
        throw blocked("Application transition content uses an unsupported value type.");
    }

    private static String quote(String value) {
        if (value.chars().anyMatch(c -> c < 0x20 || c >= 0x7f)) {
            throw blocked("Application transition content must be ASCII.");
        }
        StringBuilder builder = new StringBuilder("\"");
        for (char c : value.toCharArray()) {
            if (c == '"' || c == '\\') {
                builder.append('\\');
            }
            builder.append(c);
        }
        return builder.append('"').toString();
    }

    private static boolean keysEqual(JsonNode node, Set<String> expected) {
        Set<String> actual = new java.util.HashSet<>();
        for (Iterator<String> names = node.propertyNames().iterator(); names.hasNext(); ) {
            actual.add(names.next());
        }
        return actual.equals(expected);
    }

    /**
     * ADR-093 D13: the migration fingerprint claimed by verified content. Call only after {@link #verify}; it is the
     * Flyway-history digest that protected Operations computes and that Core reproduces against live state.
     */
    static String migrationFingerprint(String verifiedContent) {
        return text(MAPPER.readTree(verifiedContent), "migrationFingerprint");
    }

    private static String text(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || !value.isString()) {
            throw blocked("Application transition content has unsupported or missing fields.");
        }
        return value.asString();
    }

    private static void requireHex(String value) {
        if (value == null || !value.matches("[0-9a-f]{64}")) {
            throw blocked("Application transition evidence is malformed.");
        }
    }

    static String sha256(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
