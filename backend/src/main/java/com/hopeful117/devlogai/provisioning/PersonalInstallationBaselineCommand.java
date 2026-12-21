package com.hopeful117.devlogai.provisioning;

import ch.qos.logback.classic.Level;
import org.postgresql.ds.PGSimpleDataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoders;
import org.springframework.transaction.support.TransactionTemplate;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.Map;
import java.util.UUID;
import java.util.function.BiFunction;

/**
 * Typed local Core boundary for the one-time prospective personal-installation baseline.
 * The selected Operations manager enforces the inherited maintenance descriptor before invoking
 * this command. No REST/MCP binding exists.
 */
public final class PersonalInstallationBaselineCommand {
    public static final String NAME = "personal-installation-baseline";
    private static final int MAX_LINE = 262_144;

    private PersonalInstallationBaselineCommand() {}

    public static int run(String[] args) {
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        if (args.length > 1 && !"reconcile".equals(args[1]) && System.console() != null) {
            System.err.println("Prospective baseline blocked: private human proof and authority require a captured pipe.");
            return 1;
        }
        return invoke(args, System.getenv(), System.in, System.out, System.err, Clock.systemUTC(),
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token));
    }

    static int invoke(String[] args, Map<String, String> env, InputStream input, PrintStream out,
                      PrintStream err, Clock clock, BiFunction<String, String, Jwt> decode) {
        try {
            if (args.length < 3 || !NAME.equals(args[0])) {
                throw blocked("Expected an operation mode, exact installation identity, and operation ID.");
            }
            String mode = args[1];
            String installation = required(env, "DEVLOG_STANDALONE_INSTALLATION_ID");
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[2])) {
                throw blocked("Standalone identity is disabled or does not match.");
            }
            UUID operationId = "successor".equals(mode) ? null : uuid(args[3]);
            String issuer = env.get("KEYCLOAK_ISSUER_URI");
            if (!FirstProjectCommand.ISSUER.equals(issuer)
                    || !"devlog-core".equals(env.get("KEYCLOAK_AUDIENCE"))) {
                throw blocked("Configured issuer or Core audience does not match.");
            }
            String agent = env.get("KEYCLOAK_MCP_AGENT_PRINCIPAL_ID");
            if (agent == null || !agent.matches(
                    "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")) {
                throw blocked("Configured service-agent identity is unavailable.");
            }
            String serviceSecret = required(env, "DEVLOG_SERVICE_AUTH_SECRET");
            if (!serviceSecret.matches("[0-9a-f]{64}")) {
                throw blocked("Core protection-verification key is unavailable.");
            }
            javax.sql.DataSource source = dataSource(env);
            JdbcTemplate db = new JdbcTemplate(source);
            ProspectiveInstallationBaselineService service =
                    new ProspectiveInstallationBaselineService(db, clock);
            TransactionTemplate tx = new TransactionTemplate(new DataSourceTransactionManager(source));

            switch (mode) {
                case "assess" -> {
                    requireArgs(args, 5);
                    String subject = args[4];
                    VerifiedRecoveryHuman human = proof(issuer, subject, input, clock, agent, decode);
                    var result = tx.execute(status -> service.assess(installation, issuer, human, operationId));
                    out.printf("Eligible for prospective baseline assessment: %s %s %s%n",
                            result.installation(), result.subject(), result.operationId());
                }
                case "authorize" -> {
                    requireArgs(args, 16);
                    ProspectiveInstallationBaselineService.Evidence evidence = evidence(args, input);
                    String confirmation = line(input);
                    VerifiedRecoveryHuman human = proof(issuer, args[4], input, clock, agent, decode);
                    if (!human.subject().equals(evidence.subject())) {
                        throw blocked("Authenticated human does not match the final plan subject.");
                    }
                    var result = tx.execute(status ->
                            service.issue(evidence, human, confirmation, serviceSecret));
                    out.printf("authorization=%s%noperation=%s%nexpires=%s%nplan=%s%ncapability=%s%n",
                            result.authorizationId(), result.operationId(), result.expiresAt(),
                            result.finalPlanSha256(), result.capability());
                }
                case "apply" -> {
                    requireArgs(args, 17);
                    ProspectiveInstallationBaselineService.Evidence evidence = evidence(args, input);
                    String confirmation = line(input);
                    VerifiedRecoveryHuman human = proof(issuer, args[4], input, clock, agent, decode);
                    UUID authorization = uuid(args[5]);
                    String capability = line(input);
                    if (!human.subject().equals(evidence.subject())) {
                        throw blocked("Authenticated human does not match the final plan subject.");
                    }
                    var result = tx.execute(status -> service.apply(
                            evidence, human, authorization, capability, confirmation, serviceSecret));
                    out.printf("%s prospective baseline %s; operation %s; authorization %s; plan %s.%n",
                            result.created() ? "Established" : "Reconciled", result.baselineId(),
                            result.operationId(), result.authorizationId(), result.finalPlanSha256());
                }
                case "reconcile" -> {
                    requireArgs(args, 4);
                    var result = tx.execute(status ->
                            service.reconcileOperation(installation, issuer, operationId));
                    out.printf("Baseline state: %s%noperation=%s%ninstallation=%s%n",
                            result.state(), result.operationId(), result.installation());
                    if (result.authorizationId() != null) {
                        out.printf("authorization=%s%nplan=%s%n", result.authorizationId(),
                                result.finalPlanSha256());
                    }
                    if (result.baselineId() != null) {
                        out.printf("baseline=%s%nsubject=%s%nestablished=%s%n", result.baselineId(),
                                result.humanSubject(), result.establishedAt());
                    }
                }
                case "successor" -> {
                    requireArgs(args, 14);
                    String observation = line(input);
                    // ADR-093 D5: the exact canonical transition content is the second private line.
                    String transitionContent = line(input);
                    var evidence = new ProspectiveInstallationBaselineService.SuccessorEvidence(
                            installation, sha256(args[3]), sha256(args[4]), sha256(args[5]),
                            sha256(args[6]), args[7], observation, sha256(args[8]),
                            sha256(args[9]), sha256(args[10]), sha256(args[11]), sha256(args[12]),
                            sha256(args[13]));
                    var result = tx.execute(status ->
                            service.recordSuccessor(evidence, transitionContent, serviceSecret));
                    out.printf("%s baseline=%s receipt=%s predecessor=%s successor=%s transition=%s%n",
                            result.created() ? "Recorded" : "Reconciled", result.baselineId(),
                            result.receiptId(), result.predecessorOperationsManifest(),
                            result.successorOperationsManifest(), result.transitionEvidenceSha256());
                }
                case "revoke" -> {
                    requireArgs(args, 6);
                    UUID authorization = uuid(args[4]);
                    String subject = args[5];
                    String confirmation = line(input);
                    VerifiedRecoveryHuman human = proof(issuer, subject, input, clock, agent, decode);
                    tx.executeWithoutResult(status ->
                            service.revoke(installation, issuer, authorization, human, confirmation));
                    out.printf("Revoked exceptional baseline authorization %s.%n", authorization);
                }
                default -> throw blocked("Unsupported prospective installation baseline operation.");
            }
            return 0;
        } catch (FirstProjectProvisioning.Blocked exception) {
            err.println("Prospective baseline blocked: " + exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("Prospective baseline blocked: Core could not verify or persist the operation.");
        }
        return 1;
    }

    private static ProspectiveInstallationBaselineService.Evidence evidence(String[] args, InputStream input) {
        // authorize: name, mode, installation, op, subject, ops, candidate, release, config schema,
        // config sha, runtime sha, state sha, protection ref, protection sha, protection evidence, MAC
        // apply inserts the authorization ID at index 5 and shifts the remaining fields by one.
        boolean apply = "apply".equals(args[1]);
        int base = apply ? 6 : 5;
        String observation = line(input);
        return new ProspectiveInstallationBaselineService.Evidence(
                args[2], FirstProjectCommand.ISSUER, args[4], uuid(args[3]),
                sha256(args[base]), sha256(args[base + 1]), sha256(args[base + 2]),
                args[base + 3], observation, sha256(args[base + 4]), sha256(args[base + 5]),
                sha256(args[base + 6]), uuid(args[base + 7]), sha256(args[base + 8]),
                sha256(args[base + 9]), sha256(args[base + 10]));
    }

    private static VerifiedRecoveryHuman proof(String issuer, String subject, InputStream input,
                                                Clock clock, String agent,
                                                BiFunction<String, String, Jwt> decode) {
        return VerifiedRecoveryHuman.verify(issuer, subject, new ByteArrayInputStream(line(input)
                .getBytes(StandardCharsets.US_ASCII)), clock, agent, decode);
    }

    private static String line(InputStream input) {
        try {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            int next;
            while ((next = input.read()) != -1 && next != '\n') {
                if (bytes.size() >= MAX_LINE) {
                    throw blocked("Required private input is oversized.");
                }
                bytes.write(next);
            }
            String value = bytes.toString(StandardCharsets.UTF_8).strip();
            if (value.isEmpty()) {
                throw blocked("Required private input is empty.");
            }
            return value;
        } catch (IOException exception) {
            throw blocked("Required private input could not be read.");
        }
    }

    private static void requireArgs(String[] args, int expected) {
        if (args.length != expected) {
            throw blocked("The selected operation has an invalid argument count.");
        }
    }

    private static UUID uuid(String value) {
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException exception) {
            throw blocked("Operation or authorization identity is malformed.");
        }
    }

    private static String sha256(String value) {
        if (value == null || !value.matches("[0-9a-f]{64}")) {
            throw blocked("A valid exact evidence digest is required.");
        }
        return value;
    }

    private static PGSimpleDataSource dataSource(Map<String, String> env) {
        PGSimpleDataSource source = new PGSimpleDataSource();
        source.setUrl(required(env, "DB_URL"));
        source.setUser(required(env, "DB_USERNAME"));
        source.setPassword(required(env, "DB_PASSWORD"));
        source.setConnectTimeout(5);
        source.setSocketTimeout(25);
        return source;
    }

    private static String required(Map<String, String> env, String name) {
        String value = env.get(name);
        if (value == null || value.isBlank()) {
            throw blocked("Required Core configuration is missing.");
        }
        return value;
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
