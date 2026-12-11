package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtException;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BiFunction;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProjectOwnerRecoveryCommandTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String DESTINATION = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String MEMBERSHIP = "00000000-0000-4000-8000-000000000009";
    private static final String DIGEST = "a".repeat(64);
    private static final Map<String, String> ENV = Map.of(
            "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
            "KEYCLOAK_ISSUER_URI", FirstProjectCommand.ISSUER,
            "KEYCLOAK_AUDIENCE", "devlog-core");

    @Test
    void applyWithAnUnverifiedDestinationIsRefusedBeforeAnyDatabaseAccess() {
        var opened = new AtomicInteger();
        BiFunction<String, String, Jwt> rejects = (issuer, token) -> {
            throw new JwtException("signature invalid");
        };
        var err = new ByteArrayOutputStream();
        int status = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "apply", INSTALLATION, DESTINATION, DIGEST, MEMBERSHIP},
                ENV, new ByteArrayInputStream("a.b.c".getBytes(StandardCharsets.US_ASCII)),
                new PrintStream(new ByteArrayOutputStream()), new PrintStream(err), Clock.systemUTC(), rejects,
                env -> {
                    opened.incrementAndGet();
                    throw new AssertionError("database must not be opened for an unverified destination");
                });
        assertEquals(1, status);
        assertEquals(0, opened.get());
        assertTrue(err.toString(StandardCharsets.UTF_8).contains("Identity proof was rejected"));
    }

    @Test
    void applyRequiresTheAuthorisedDigestAndAtLeastOneMembership() {
        var err = new ByteArrayOutputStream();
        int status = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "apply", INSTALLATION, DESTINATION, MEMBERSHIP},
                ENV, new ByteArrayInputStream(new byte[0]), new PrintStream(new ByteArrayOutputStream()),
                new PrintStream(err), Clock.systemUTC(), (issuer, token) -> {
                    throw new AssertionError("no identity check without a digest");
                }, env -> {
                    throw new AssertionError("no database without a digest");
                });
        assertEquals(1, status);
        assertTrue(err.toString(StandardCharsets.UTF_8).contains("requires the authorised plan digest"));
    }

    @Test
    void installationAndIssuerMustMatchTheConfiguredStandalone() {
        var err = new ByteArrayOutputStream();
        int status = ProjectOwnerRecoveryCommand.invoke(
                new String[]{ProjectOwnerRecoveryCommand.NAME, "plan", "devlog-ffffffffffffffff", DESTINATION, MEMBERSHIP},
                ENV, new ByteArrayInputStream(new byte[0]), new PrintStream(new ByteArrayOutputStream()),
                new PrintStream(err), Clock.systemUTC(), (issuer, token) -> null, env -> {
                    throw new AssertionError("no database for a mismatched installation");
                });
        assertEquals(1, status);
        assertTrue(err.toString(StandardCharsets.UTF_8).contains("installation identity does not match"));
    }
}
