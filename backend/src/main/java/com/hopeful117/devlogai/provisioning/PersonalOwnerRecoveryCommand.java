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
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import java.util.function.BiFunction;

/**
 * Typed local Core boundary for the personal additive-owner operation. The selected Operations
 * manager calls this command only after its installation journal, source, protection and human
 * confirmation gates. There is deliberately no REST/MCP binding.
 */
public final class PersonalOwnerRecoveryCommand {
    public static final String NAME = "personal-project-owner";
    private static final String CLIENT = VerifiedRecoveryHuman.CLIENT;
    private static final int MAX_LINE = 16_384;

    private PersonalOwnerRecoveryCommand() {}

    public static int run(String[] args) {
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        if (args.length > 1 && "authorize".equals(args[1]) && System.console() != null) {
            System.err.println("Personal ownership recovery blocked: one-time authority requires a captured private pipe.");
            return 1;
        }
        return invoke(args, System.getenv(), System.in, System.out, System.err, Clock.systemUTC(),
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token));
    }

    static int invoke(String[] args, Map<String, String> env, InputStream input, PrintStream out,
                      PrintStream err, Clock clock, BiFunction<String, String, Jwt> decode) {
        try {
            if (args.length < 2 || !NAME.equals(args[0])) {
                throw blocked("Expected an operation mode and exact installation identity.");
            }
            String mode = args[1];
            String installation = required(env, "DEVLOG_STANDALONE_INSTALLATION_ID");
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[2])) {
                throw blocked("Standalone identity is disabled or does not match.");
            }
            String issuer = env.get("KEYCLOAK_ISSUER_URI");
            if (!FirstProjectCommand.ISSUER.equals(issuer) || !CLIENT.equals(env.get("KEYCLOAK_AUDIENCE"))) {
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
            PersonalOwnershipRecoveryService service = new PersonalOwnershipRecoveryService(db, clock);
            TransactionTemplate tx = new TransactionTemplate(new DataSourceTransactionManager(source));

            switch (mode) {
                case "enroll" -> {
                    requireArgs(args, 6);
                    String subject = args[3];
                    String enrollmentMode = args[4];
                    UUID operation = uuid(args[5], "operation");
                    String confirmation = line(input);
                    VerifiedRecoveryHuman operator = proof(issuer, subject, input, clock, agent, decode);
                    VerifiedRecoveryHuman approval = proof(issuer, subject, input, clock, agent, decode);
                    PersonalOwnershipRecoveryService.Enrollment result = tx.execute(status ->
                            service.enroll(installation, issuer, operator, approval, enrollmentMode,
                                    operation, confirmation));
                    out.printf("%s personal operator enrollment %s.%n",
                            result.created() ? "Recorded" : "Reconciled", result.operationId());
                }
                case "revoke-operator" -> {
                    requireArgs(args, 5);
                    UUID operation = uuid(args[4], "operation");
                    String subject = args[3];
                    String confirmation = line(input);
                    VerifiedRecoveryHuman operator = proof(issuer, subject, input, clock, agent, decode);
                    VerifiedRecoveryHuman approval = proof(issuer, subject, input, clock, agent, decode);
                    var result = tx.execute(status -> service.revokeOperator(
                            installation, issuer, operator, approval, operation, confirmation));
                    out.printf("Revoked personal operator enrollment %s.%n", result.operationId());
                }
                case "plan" -> {
                    requireArgs(args, 9);
                    UUID project = uuid(args[3], "project");
                    String beneficiarySubject = args[4];
                    String operatorSubject = args[5];
                    UUID backupSet = uuid(args[6], "backup set");
                    String backupDigest = sha256(args[7]);
                    String releaseDigest = sha256(args[8]);
                    VerifiedRecoveryHuman beneficiary = proof(
                            issuer, beneficiarySubject, input, clock, agent, decode);
                    VerifiedRecoveryHuman operator = proof(issuer, operatorSubject, input, clock, agent, decode);
                    VerifiedPersonalProtection protection = VerifiedPersonalProtection.verify(
                            installation, issuer, project, beneficiarySubject, operatorSubject, backupSet,
                            backupDigest, releaseDigest, null, line(input), serviceSecret);
                    var tip = selectedManagerTip(input, serviceSecret);
                    var result = tx.execute(status -> service.plan(
                            installation, issuer, project, beneficiary, operator, protection, tip));
                    out.printf("Plan digest: %s%nProject: %s%nBeneficiary: %s%nOperator: %s%n",
                            result.digest(), result.project(), result.beneficiary(), result.approver());
                    out.printf("Existing membership snapshot rows: %d%n", result.membershipSnapshot().size());
                }
                case "authorize" -> {
                    requireArgs(args, 11);
                    UUID project = uuid(args[3], "project");
                    String beneficiarySubject = args[4];
                    String operatorSubject = args[5];
                    UUID backupSet = uuid(args[6], "backup set");
                    String backupDigest = sha256(args[7]);
                    String releaseDigest = sha256(args[8]);
                    UUID operation = uuid(args[9], "operation");
                    String digest = sha256(args[10]);
                    String confirmation = line(input);
                    VerifiedRecoveryHuman beneficiary = proof(
                            issuer, beneficiarySubject, input, clock, agent, decode);
                    VerifiedRecoveryHuman operator = proof(issuer, operatorSubject, input, clock, agent, decode);
                    VerifiedPersonalProtection protection = VerifiedPersonalProtection.verify(
                            installation, issuer, project, beneficiarySubject, operatorSubject, backupSet,
                            backupDigest, releaseDigest, digest, line(input), serviceSecret);
                    var tip = selectedManagerTip(input, serviceSecret);
                    var result = tx.execute(status -> service.issue(installation, issuer, project,
                            beneficiary, operator, protection, operation, digest, confirmation, tip));
                    // This is a one-time capability. It is returned only to the manager's captured
                    // pipe; the manager must retain it in memory and must never journal or log it.
                    out.printf("authorization=%s%noperation=%s%nexpires=%s%ndigest=%s%ncapability=%s%n",
                            result.authorizationId(), result.operationId(), result.expiresAt(),
                            result.digest(), result.capability());
                }
                case "apply" -> {
                    requireArgs(args, 12);
                    UUID authorization = uuid(args[3], "authorization");
                    UUID operation = uuid(args[4], "operation");
                    UUID project = uuid(args[5], "project");
                    String beneficiarySubject = args[6];
                    String operatorSubject = args[7];
                    UUID backupSet = uuid(args[8], "backup set");
                    String backupDigest = sha256(args[9]);
                    String releaseDigest = sha256(args[10]);
                    String digest = sha256(args[11]);
                    VerifiedRecoveryHuman beneficiary = proof(
                            issuer, beneficiarySubject, input, clock, agent, decode);
                    VerifiedRecoveryHuman operator = proof(issuer, operatorSubject, input, clock, agent, decode);
                    String capability = line(input);
                    VerifiedPersonalProtection protection = VerifiedPersonalProtection.verify(
                            installation, issuer, project, beneficiarySubject, operatorSubject, backupSet,
                            backupDigest, releaseDigest, digest, line(input), serviceSecret);
                    var tip = selectedManagerTip(input, serviceSecret);
                    var result = tx.execute(status -> service.apply(authorization, operation, project,
                            beneficiary, operator, digest, protection, capability, tip));
                    out.printf("%s additive owner grant operation %s; membership %s; plan %s.%n",
                            result.applied() ? "Applied" : "Reconciled", result.operationId(),
                            result.membership(), result.digest());
                }
                case "revoke-authorization" -> {
                    requireArgs(args, 5);
                    UUID authorization = uuid(args[3], "authorization");
                    String subject = args.length > 4 ? args[4] : "";
                    String confirmation = line(input);
                    VerifiedRecoveryHuman operator = proof(issuer, subject, input, clock, agent, decode);
                    tx.executeWithoutResult(status ->
                            service.revokeAuthorization(authorization, operator, confirmation));
                    out.printf("Revoked recovery authorization %s.%n", authorization);
                }
                case "reconcile" -> {
                    requireArgs(args, 4);
                    var state = tx.execute(status -> service.reconcile(uuid(args[3], "operation")));
                    out.printf("Recovery state: %s%nOperation: %s%nAuthorization: %s%nProject: %s%n"
                                    + "Membership: %s%nBeneficiary: %s%nPlan: %s%n",
                            state.state(), state.operationId(), state.authorizationId(), state.project(),
                            state.membership(), state.beneficiary(), state.digest());
                }
                default -> throw blocked("Unsupported personal ownership recovery mode.");
            }
            return 0;
        } catch (FirstProjectProvisioning.Blocked exception) {
            err.println("Personal ownership recovery blocked: " + exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("Personal ownership recovery blocked: Core could not verify or persist the operation.");
        }
        return 1;
    }

    private static VerifiedRecoveryHuman proof(String issuer, String subject, InputStream input, Clock clock,
                                                String agent, BiFunction<String, String, Jwt> decode) {
        return VerifiedRecoveryHuman.verify(issuer, subject, new ByteArrayInputStream(line(input)
                .getBytes(StandardCharsets.US_ASCII)), clock, agent, decode);
    }

    /**
     * ADR-093 D9/D1: the protected manager sends an empty line when no prospective baseline exists, and an
     * authenticated tip otherwise. Core still decides whether that choice is applicable; an empty line here
     * can only lead to a refusal when a baseline exists. Truncated input (EOF before newline) is refused.
     */
    static ProspectiveInstallationBaselineService.SelectedManagerTip selectedManagerTip(
            InputStream input, String serviceSecret) {
        try {
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            int next;
            boolean terminated = false;
            while ((next = input.read()) != -1) {
                if (next == '\n') {
                    terminated = true;
                    break;
                }
                if (bytes.size() >= MAX_LINE) {
                    throw blocked("Required private input is oversized.");
                }
                bytes.write(next);
            }
            if (!terminated) {
                throw blocked("Required private input is incomplete.");
            }
            String tipLine = bytes.toString(StandardCharsets.US_ASCII).strip();
            return tipLine.isEmpty() ? null
                    : ProspectiveInstallationBaselineService.parseSelectedManagerTip(tipLine, serviceSecret);
        } catch (IOException exception) {
            throw blocked("Required private input could not be read.");
        }
    }

    private static String line(InputStream input) {
        try {
            java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
            int next;
            while ((next = input.read()) != -1 && next != '\n') {
                if (bytes.size() >= MAX_LINE) {
                    throw blocked("Required private input is oversized.");
                }
                bytes.write(next);
            }
            String first = bytes.toString(StandardCharsets.US_ASCII).strip();
            if (first.isEmpty()) {
                throw blocked("Required private input is empty.");
            }
            return first;
        } catch (IOException exception) {
            throw blocked("Required private input could not be read.");
        }
    }

    private static void requireArgs(String[] args, int expected) {
        if (args.length != expected) {
            throw blocked("The selected operation has an invalid argument count.");
        }
    }

    private static UUID uuid(String value, String name) {
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException exception) {
            throw blocked("The " + name + " identity is invalid.");
        }
    }

    private static String sha256(String value) {
        if (value == null || !value.matches("[0-9a-f]{64}")) {
            throw blocked("A valid exact-plan digest is required.");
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
