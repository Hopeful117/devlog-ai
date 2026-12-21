package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * ADR-093 D5: pure verification of canonical application-transition content. The vector is the canonical body
 * produced by the protected Python manager (tools/standalone/deploy.py, json.dumps sort_keys, compact separators).
 */
class ApplicationTransitionContentTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    /** Canonical body as produced by Python json.dumps(sort_keys=True, separators=(",", ":")). */
    private static final String PYTHON_CONTENT = "{\"applicationTransition\":{\"fromCandidateManifestSha256\":\""
            + "5".repeat(64) + "\",\"fromReleaseManifestSha256\":\"" + "6".repeat(64)
            + "\",\"toCandidateManifestSha256\":\"" + "1".repeat(64) + "\",\"toReleaseManifestSha256\":\""
            + "6".repeat(64) + "\"},\"archiveSha256\":\"" + "1".repeat(64)
            + "\",\"attestationBundleSha256\":null,\"candidateManifestSha256\":\"" + "1".repeat(64)
            + "\",\"configurationObservationSha256\":\"" + "b".repeat(64)
            + "\",\"installationId\":\"" + INSTALLATION + "\",\"migrationFingerprint\":\"" + "2".repeat(64)
            + "\",\"predecessorOperationsManifestSha256\":\"" + "4".repeat(64)
            + "\",\"releaseManifestSha256\":\"" + "6".repeat(64)
            + "\",\"runtimeObservationSha256\":\"" + "7".repeat(64) + "\",\"schemaVersion\":2,"
            + "\"source\":{\"repository\":\"Hopeful117/devlog-ai\",\"sha\":\"" + "b".repeat(40)
            + "\",\"workflow\":{\"path\":\"release.yml\",\"sha\":\"" + "c".repeat(40) + "\"}},"
            + "\"stateObservationSha256\":\"" + "8".repeat(64) + "\",\"successorOperationsManifestSha256\":\""
            + "9".repeat(64) + "\"}";
    private static final String PYTHON_HASH = "1fe531caff8eb7a75efbc30905ef8b1335fb5c54b4e3d5d4298edc580012cf49";

    private static final ApplicationTransitionContent.Expected EXPECTED =
            new ApplicationTransitionContent.Expected(INSTALLATION, "4".repeat(64), "9".repeat(64),
                    "1".repeat(64), "6".repeat(64), "b".repeat(64), "7".repeat(64), "8".repeat(64),
                    "5".repeat(64), "6".repeat(64));

    @Test
    void pythonCanonicalContentIsAcceptedOnlyWhenItMatchesEveryBoundFact() {
        assertEquals(PYTHON_HASH, ApplicationTransitionContent.sha256(PYTHON_CONTENT));
        assertDoesNotThrow(() -> ApplicationTransitionContent.verify(PYTHON_CONTENT, PYTHON_HASH, EXPECTED));
    }

    @Test
    void contentThatDoesNotMatchItsAuthenticatedHashIsRefused() {
        var error = assertThrows(FirstProjectProvisioning.Blocked.class, () ->
                ApplicationTransitionContent.verify(PYTHON_CONTENT, "0".repeat(64), EXPECTED));
        assertEquals("Application transition content does not match its authenticated hash.", error.getMessage());
    }

    @Test
    void validAuthenticatedHashOverInconsistentContentIsStillRefused() {
        // A valid hash (as a MAC would cover) over content that names another installation must not pass.
        String foreign = PYTHON_CONTENT.replace(INSTALLATION, "devlog-ffffffffffffffff");
        assertRefused(foreign, "Application transition belongs to another installation.");
    }

    @Test
    void incorrectPredecessorOrSuccessorIdentityIsRefused() {
        assertRefused(PYTHON_CONTENT.replace("\"predecessorOperationsManifestSha256\":\"" + "4".repeat(64),
                        "\"predecessorOperationsManifestSha256\":\"" + "d".repeat(64)),
                "Application transition does not bind the verified successor continuity.");
        assertRefused(PYTHON_CONTENT.replace("\"successorOperationsManifestSha256\":\"" + "9".repeat(64),
                        "\"successorOperationsManifestSha256\":\"" + "e".repeat(64)),
                "Application transition does not bind the verified successor continuity.");
    }

    @Test
    void incorrectSourceOrDestinationApplicationIdentityIsRefused() {
        // Source: the transition must start from the recorded chain identity.
        assertRefused(PYTHON_CONTENT.replace("\"fromCandidateManifestSha256\":\"" + "5".repeat(64),
                        "\"fromCandidateManifestSha256\":\"" + "d".repeat(64)),
                "Application transition does not start from the recorded application identity.");
        // Destination: toCandidate/toRelease must equal the verified candidate and release.
        assertRefused(PYTHON_CONTENT.replace("\"toReleaseManifestSha256\":\"" + "6".repeat(64),
                        "\"toReleaseManifestSha256\":\"" + "d".repeat(64)),
                "Application transition does not bind the candidate and release identity.");
        // Top-level candidate must also equal the verified candidate.
        assertRefused(PYTHON_CONTENT.replace("\"candidateManifestSha256\":\"" + "1".repeat(64),
                        "\"candidateManifestSha256\":\"" + "d".repeat(64)),
                "Application transition does not bind the candidate and release identity.");
    }

    @Test
    void requiredObservationsAreBound() {
        assertRefused(PYTHON_CONTENT.replace("\"runtimeObservationSha256\":\"" + "7".repeat(64),
                        "\"runtimeObservationSha256\":\"" + "d".repeat(64)),
                "Application transition does not bind the required observations.");
    }

    @Test
    void missingMalformedOrAmbiguousContentIsRefused() {
        assertRefused(null, "Application transition content is missing or malformed.");
        assertRefused("", "Application transition content is missing or malformed.");
        assertRefused("not json", "Application transition content is malformed.");
        assertRefused(PYTHON_CONTENT.replace("\"schemaVersion\":2,", "\"schemaVersion\":2,\"schemaVersion\":2,"),
                "Application transition content is malformed.");
        assertRefused(PYTHON_CONTENT.replace(",\"schemaVersion\":2", ",\"schemaVersion\":\"2\""),
                "Application transition content uses an unsupported schema version.");
        assertRefused(PYTHON_CONTENT.replace("\"schemaVersion\":2,", "\"schemaVersion\":2,\"unexpected\":true,"),
                "Application transition content has unsupported or missing fields.");
        assertRefused(PYTHON_CONTENT.replace("\"schemaVersion\":2,", ""),
                "Application transition content has unsupported or missing fields.");
        assertRefused(PYTHON_CONTENT.replace("{\"applicationTransition\"", "{ \"applicationTransition\""),
                "Application transition content is not in canonical form.");
        assertRefused(PYTHON_CONTENT.replace("\"migrationFingerprint\":\"" + "2".repeat(64),
                        "\"migrationFingerprint\":\"XYZ"),
                "Application transition evidence is malformed.");
    }

    private static void assertRefused(String content, String message) {
        String hash = content == null ? "0".repeat(64) : ApplicationTransitionContent.sha256(content);
        var error = assertThrows(FirstProjectProvisioning.Blocked.class, () ->
                ApplicationTransitionContent.verify(content, hash, EXPECTED));
        assertEquals(message, error.getMessage());
    }

    /** ADR-093 D13 residual B: Core's digest of the Flyway history text equals the Operations vector. */
    @Test
    void flywayHistoryDigestMatchesTheOperationsVector() {
        String history = "1:-1234567:true\n2:42:true\n110:987654321:true\n111:-7:true";
        org.junit.jupiter.api.Assertions.assertEquals(
                "d4bde157547f4f39f0d2981208a29520fce09e67ef7beaa0daffc5764ce2d06a",
                ApplicationTransitionContent.sha256(history));
    }
}
