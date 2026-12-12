package com.hopeful117.devlogai.provisioning;

import org.junit.jupiter.api.Test;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class ProjectOwnershipAssignmentCommandTest {

    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final String SUBJECT = "92cb6415-6593-49d5-9158-118e28c7f226";
    private static final String PROJECT = "6f1d6c1e-4f0a-4d55-9c3e-2a7b8c9d0e11";
    private static final String DIGEST = "a".repeat(64);

    private static final Map<String, String> ENV = Map.of(
            "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION,
            "KEYCLOAK_ISSUER_URI", FirstProjectCommand.ISSUER,
            "KEYCLOAK_AUDIENCE", "devlog-core");

    private static int run(String[] args, String stdin, ByteArrayOutputStream err) {
        return ProjectOwnershipAssignmentCommand.invoke(args, ENV,
                new ByteArrayInputStream(stdin.getBytes(StandardCharsets.US_ASCII)),
                new PrintStream(new ByteArrayOutputStream()), new PrintStream(err),
                Clock.systemUTC(), (issuer, token) -> {
                    throw new AssertionError("no token may be decoded when the identity proof is absent");
                });
    }

    @Test
    void applyWithoutAValidRecipientIdentityIsRefusedBeforeAnyDatabaseSession() {
        ByteArrayOutputStream err = new ByteArrayOutputStream();

        int code = run(new String[] {ProjectOwnershipAssignmentCommand.NAME, "apply", INSTALLATION, SUBJECT, DIGEST, PROJECT},
                "not-a-token", err);

        assertThat(code).isEqualTo(1);
        assertThat(err.toString(StandardCharsets.UTF_8)).contains("Identity proof was rejected");
    }

    @Test
    void mismatchedInstallationIdentityIsRefused() {
        ByteArrayOutputStream err = new ByteArrayOutputStream();

        int code = ProjectOwnershipAssignmentCommand.invoke(
                new String[] {ProjectOwnershipAssignmentCommand.NAME, "plan", "devlog-ffffffffffffffff", SUBJECT, PROJECT},
                ENV, new ByteArrayInputStream(new byte[0]), new PrintStream(new ByteArrayOutputStream()),
                new PrintStream(err), Clock.systemUTC(), (issuer, token) -> null);

        assertThat(code).isEqualTo(1);
        assertThat(err.toString(StandardCharsets.UTF_8)).contains("installation identity does not match");
    }

    @Test
    void unknownModeIsRefused() {
        ByteArrayOutputStream err = new ByteArrayOutputStream();

        int code = run(new String[] {ProjectOwnershipAssignmentCommand.NAME, "grant", INSTALLATION, SUBJECT, PROJECT},
                "", err);

        assertThat(code).isEqualTo(1);
        assertThat(err.toString(StandardCharsets.UTF_8)).contains("Mode must be plan or apply");
    }
}
