package com.hopeful117.devlogai.provisioning;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.UUID;

/**
 * Core-verified Operations attestation for a cold, independently verified installation backup.
 * The existing service-auth secret is domain-separated before use; it is never stored in the
 * database or included in command output.
 */
final class VerifiedPersonalProtection {
    private static final String DERIVATION_CONTEXT = "devlog-personal-owner-protection-key-v1";

    private final UUID backupSetId;
    private final String backupSha256;
    private final String sourceReleaseSha256;
    private final String evidenceSha256;

    private VerifiedPersonalProtection(UUID backupSetId, String backupSha256,
                                       String sourceReleaseSha256, String evidenceSha256) {
        this.backupSetId = backupSetId;
        this.backupSha256 = backupSha256;
        this.sourceReleaseSha256 = sourceReleaseSha256;
        this.evidenceSha256 = evidenceSha256;
    }

    UUID backupSetId() {
        return backupSetId;
    }

    String backupSha256() {
        return backupSha256;
    }

    String sourceReleaseSha256() {
        return sourceReleaseSha256;
    }

    String evidenceSha256() {
        return evidenceSha256;
    }

    static VerifiedPersonalProtection verify(String installation, String issuer, UUID project,
                                             String beneficiary, String approver, UUID backupSetId,
                                             String backupSha256, String sourceReleaseSha256,
                                             String planDigest, String suppliedMac, String serviceSecret) {
        if (installation == null || !installation.matches("devlog-[0-9a-f]{16}")
                || !FirstProjectCommand.ISSUER.equals(issuer) || project == null || backupSetId == null
                || !isSubject(beneficiary) || !isSubject(approver) || !isSha256(backupSha256)
                || !isSha256(sourceReleaseSha256)
                || (planDigest != null && !isSha256(planDigest))
                || suppliedMac == null || !suppliedMac.matches("[0-9a-f]{64}")
                || serviceSecret == null || !serviceSecret.matches("[0-9a-f]{64}")) {
            throw blocked("Verified backup protection evidence is incomplete or malformed.");
        }
        String canonical = canonical(installation, issuer, project, beneficiary, approver,
                backupSetId, backupSha256, sourceReleaseSha256, planDigest);
        byte[] expected = hmac(deriveKey(serviceSecret), canonical.getBytes(StandardCharsets.UTF_8));
        byte[] actual = HexFormat.of().parseHex(suppliedMac);
        if (!MessageDigest.isEqual(expected, actual)) {
            throw blocked("Operations protection attestation did not verify.");
        }
        String baseEvidence = canonical(installation, issuer, project, beneficiary, approver,
                backupSetId, backupSha256, sourceReleaseSha256, null);
        String evidenceHash = PersonalOwnershipRecoveryService.sha256Hex(
                baseEvidence.getBytes(StandardCharsets.UTF_8));
        return new VerifiedPersonalProtection(backupSetId, backupSha256, sourceReleaseSha256, evidenceHash);
    }

    static String signForOperations(String installation, String issuer, UUID project,
                                    String beneficiary, String approver, UUID backupSetId,
                                    String backupSha256, String sourceReleaseSha256, String planDigest,
                                    String serviceSecret) {
        return HexFormat.of().formatHex(hmac(deriveKey(serviceSecret),
                canonical(installation, issuer, project, beneficiary, approver,
                        backupSetId, backupSha256, sourceReleaseSha256, planDigest)
                        .getBytes(StandardCharsets.UTF_8)));
    }

    private static String canonical(String installation, String issuer, UUID project,
                                    String beneficiary, String approver, UUID backupSetId,
                                    String backupSha256, String sourceReleaseSha256, String planDigest) {
        return "devlog-personal-owner-protection-v1\n" + installation + "\n" + issuer + "\n"
                + project + "\n" + beneficiary + "\n" + approver + "\n" + backupSetId + "\n"
                + backupSha256 + "\n" + sourceReleaseSha256 + "\n"
                + (planDigest == null ? "-" : planDigest) + "\n";
    }

    private static byte[] deriveKey(String serviceSecret) {
        return hmac(serviceSecret.getBytes(StandardCharsets.US_ASCII),
                DERIVATION_CONTEXT.getBytes(StandardCharsets.US_ASCII));
    }

    private static byte[] hmac(byte[] key, byte[] message) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key, "HmacSHA256"));
            return mac.doFinal(message);
        } catch (java.security.GeneralSecurityException exception) {
            throw new IllegalStateException("HMAC-SHA256 is unavailable", exception);
        }
    }

    private static boolean isSubject(String value) {
        return value != null
                && value.matches("[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}");
    }

    private static boolean isSha256(String value) {
        return value != null && value.matches("[0-9a-f]{64}");
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
