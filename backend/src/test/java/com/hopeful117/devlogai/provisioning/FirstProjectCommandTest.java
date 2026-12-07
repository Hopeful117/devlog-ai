package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtException;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.Consumer;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class FirstProjectCommandTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String PROOF = "synthetic.signed.fixture";
    private static final Instant NOW = Instant.parse("2026-12-07T10:00:00Z");
    private static final Map<String, String> CONFIG = Map.of(
            "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
            "KEYCLOAK_ISSUER_URI", FirstProjectCommand.ISSUER,
            "KEYCLOAK_AUDIENCE", "devlog-core");

    @Test
    void requiresExplicitInstallationAndConfiguredIssuerBeforeDecoding() {
        BiFunction<String, String, Jwt> unused = (issuer, raw) -> {
            throw new AssertionError("Identity provider should not be called");
        };
        assertTrue(reject(Map.of(), INSTALLATION, SUBJECT, unused).contains("disabled"));
        assertTrue(reject(CONFIG, "devlog-0000000000000000", SUBJECT, unused).contains("does not match"));
        var wrongIssuer = new HashMap<>(CONFIG);
        wrongIssuer.put("KEYCLOAK_ISSUER_URI", "http://localhost/realms/master");
        assertTrue(reject(wrongIssuer, INSTALLATION, SUBJECT, unused).contains("OIDC issuer"));
        assertTrue(reject(CONFIG, INSTALLATION, "user@example.invalid", unused).contains("user ID"));
    }

    @Test
    void rejectsWrongIdentityTokenTypeIssuerClientSubjectAndLifetime() {
        List<Consumer<Jwt.Builder>> faults = List.of(
                b -> b.issuer("http://devlog.localhost:18084/realms/master"),
                b -> b.audience(List.of("other-client")), b -> b.claim("azp", "other-client"),
                b -> b.claim("typ", "Bearer"),
                // A recreated account can keep the same email, but its new subject cannot claim the grant.
                b -> b.subject("4a418a99-cecc-41d9-8345-38efc80eae83"),
                b -> b.issuedAt(NOW.minusSeconds(301)), b -> b.issuedAt(NOW.plusSeconds(5)),
                b -> b.expiresAt(NOW.minusSeconds(1)));
        for (var fault : faults) {
            var builder = proof();
            fault.accept(builder);
            assertTrue(reject(CONFIG, INSTALLATION, SUBJECT, (issuer, raw) -> builder.build())
                    .contains("Identity proof was rejected"));
        }
        assertTrue(reject(CONFIG, INSTALLATION, SUBJECT, (issuer, raw) -> {
            throw new JwtException("Should never be printed: " + raw);
        }).contains("Identity proof was rejected"));
    }

    @Test
    void validIdentityMovesToDatabaseAdmission() {
        assertTrue(reject(CONFIG, INSTALLATION, SUBJECT, (issuer, raw) -> proof().build())
                .contains("Missing Core database configuration: DB_URL"));
    }

    private Jwt.Builder proof() {
        return Jwt.withTokenValue(PROOF).header("alg", "RS256").issuer(FirstProjectCommand.ISSUER)
                .subject(SUBJECT).audience(List.of("devlog-core")).claim("azp", "devlog-core")
                .claim("email", "owner@example.invalid")
                .claim("typ", "ID").issuedAt(NOW.minusSeconds(1)).expiresAt(NOW.plusSeconds(60));
    }

    private String reject(Map<String, String> env, String installation, String subject,
                          BiFunction<String, String, Jwt> decoder) {
        var out = new ByteArrayOutputStream();
        var err = new ByteArrayOutputStream();
        int exit = FirstProjectCommand.invoke(
                new String[]{FirstProjectCommand.NAME, installation, subject, "First project"}, env,
                new ByteArrayInputStream(PROOF.getBytes(StandardCharsets.US_ASCII)),
                new PrintStream(out), new PrintStream(err), Clock.fixed(NOW, ZoneOffset.UTC), decoder);
        assertEquals(1, exit);
        assertEquals("", out.toString(StandardCharsets.UTF_8));
        String message = err.toString(StandardCharsets.UTF_8);
        assertFalse(message.contains(PROOF));
        assertFalse(message.contains(SUBJECT));
        return message;
    }
}
