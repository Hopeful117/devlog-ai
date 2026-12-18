package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PersonalOwnerRecoveryCommandTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String OTHER = "4a418a99-cecc-41d9-8345-38efc80eae83";
    private static final String AGENT = "c0891313-64f5-4eec-a24a-0c1a17f15504";
    private static final String TOKEN = "synthetic.signed.fixture";
    private static final Instant NOW = Instant.parse("2026-12-18T12:00:00Z");
    private static final Map<String, String> CONFIG = Map.of(
            "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
            "KEYCLOAK_ISSUER_URI", FirstProjectCommand.ISSUER,
            "KEYCLOAK_AUDIENCE", "devlog-core",
            "KEYCLOAK_MCP_AGENT_PRINCIPAL_ID", AGENT,
            "DEVLOG_SERVICE_AUTH_SECRET", "1".repeat(64),
            "DB_URL", "jdbc:postgresql://127.0.0.1:1/unreachable",
            "DB_USERNAME", "unused",
            "DB_PASSWORD", "unused");

    @Test
    void forgedBeneficiarySubjectIsRejectedBeforeAnyDatabaseConnection() {
        var result = invoke(
                new String[]{PersonalOwnerRecoveryCommand.NAME, "plan", INSTALLATION,
                        UUIDS.project, SUBJECT, OTHER, UUIDS.protection, "2".repeat(64), "3".repeat(64)},
                CONFIG, TOKEN + "\n" + TOKEN + "\n" + "4".repeat(64) + "\n",
                (issuer, raw) -> proof(OTHER, "token-forged"));
        assertEquals(1, result.exit());
        assertTrue(result.error().contains("identity proof was rejected"));
        assertFalse(result.output().contains(TOKEN));
        assertFalse(result.error().contains(SUBJECT));
    }

    @Test
    void missingOrInvalidAgentBindingFailsClosedBeforeDatabaseConnection() {
        var missingAgent = new java.util.HashMap<>(CONFIG);
        missingAgent.remove("KEYCLOAK_MCP_AGENT_PRINCIPAL_ID");
        var result = invoke(
                new String[]{PersonalOwnerRecoveryCommand.NAME, "plan", INSTALLATION,
                        UUIDS.project, SUBJECT, OTHER, UUIDS.protection, "2".repeat(64), "3".repeat(64)},
                missingAgent, TOKEN + "\n" + TOKEN + "\n",
                (issuer, raw) -> {
                    throw new AssertionError("Identity provider must not be called");
                });
        assertEquals(1, result.exit());
        assertTrue(result.error().contains("service-agent identity"));
    }

    @Test
    void wrongIssuerAndCrossInstallationAreRejectedBeforeIdentityDecode() {
        var wrongIssuer = new java.util.HashMap<>(CONFIG);
        wrongIssuer.put("KEYCLOAK_ISSUER_URI", "http://example.invalid/realms/devlog");
        var decoder = (BiFunction<String, String, Jwt>) (issuer, raw) -> {
            throw new AssertionError("Identity provider must not be called");
        };
        var issuerResult = invoke(
                new String[]{PersonalOwnerRecoveryCommand.NAME, "plan", INSTALLATION,
                        UUIDS.project, SUBJECT, OTHER, UUIDS.protection, "2".repeat(64), "3".repeat(64)},
                wrongIssuer, "", decoder);
        assertEquals(1, issuerResult.exit());
        assertTrue(issuerResult.error().contains("issuer or Core audience"));
        var installationResult = invoke(
                new String[]{PersonalOwnerRecoveryCommand.NAME, "plan", "devlog-0000000000000000",
                        UUIDS.project, SUBJECT, OTHER, UUIDS.protection, "2".repeat(64), "3".repeat(64)},
                CONFIG, "", decoder);
        assertEquals(1, installationResult.exit());
        assertTrue(installationResult.error().contains("identity is disabled"));
    }

    private Result invoke(String[] args, Map<String, String> env, String input,
                          BiFunction<String, String, Jwt> decode) {
        var out = new ByteArrayOutputStream();
        var err = new ByteArrayOutputStream();
        int exit = PersonalOwnerRecoveryCommand.invoke(args, env,
                new ByteArrayInputStream(input.getBytes(StandardCharsets.US_ASCII)),
                new java.io.PrintStream(out), new java.io.PrintStream(err),
                Clock.fixed(NOW, ZoneOffset.UTC), decode);
        return new Result(exit, out.toString(StandardCharsets.UTF_8), err.toString(StandardCharsets.UTF_8));
    }

    private static Jwt proof(String subject, String jti) {
        return Jwt.withTokenValue(TOKEN).header("alg", "RS256").issuer(FirstProjectCommand.ISSUER)
                .subject(subject).claim("jti", jti).audience(List.of(VerifiedRecoveryHuman.CLIENT))
                .claim("azp", VerifiedRecoveryHuman.CLIENT).claim("typ", "ID")
                .claim("email_verified", true).claim("preferred_username", "person")
                .issuedAt(NOW.minusSeconds(30)).expiresAt(NOW.plusSeconds(60)).build();
    }

    private record Result(int exit, String output, String error) {}
    private static final class UUIDS {
        static final String project = "b43a2f6d-f30d-45cd-af30-078602cc30d9";
        static final String protection = "0be72ac0-f7c6-4d86-bd36-0116f970cb36";
    }
}
