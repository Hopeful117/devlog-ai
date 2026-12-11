package com.hopeful117.devlogai.provisioning;

import ch.qos.logback.classic.Level;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoders;
import org.springframework.transaction.support.TransactionTemplate;
import org.postgresql.ds.PGSimpleDataSource;

import java.io.InputStream;
import java.io.PrintStream;
import java.time.Clock;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.function.BiFunction;
import java.util.function.Function;

/**
 * Operator-only ownership recovery. Two steps, both local to the Core container:
 * {@code plan} (read-only, prints the digest to authorise) and {@code apply} (requires a
 * fresh ID token of the destination on stdin and the exact digest; applies atomically).
 * No HTTP endpoint is exposed and no Keycloak admin credential is used.
 */
public final class ProjectOwnerRecoveryCommand {
    public static final String NAME = "recover-project-owner";
    private static final String CLIENT = "devlog-core";

    private ProjectOwnerRecoveryCommand() {
    }

    /** A database session for one command invocation. */
    interface Session extends AutoCloseable {
        ProjectOwnerRecoveryService service();

        TransactionTemplate transactions();

        @Override
        void close();
    }

    public static int run(String[] args) {
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        return invoke(args, System.getenv(), System.in, System.out, System.err, Clock.systemUTC(),
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token),
                ProjectOwnerRecoveryCommand::open);
    }

    static int invoke(String[] args, Map<String, String> env, InputStream input, PrintStream out, PrintStream err,
                      Clock clock, BiFunction<String, String, Jwt> decode,
                      Function<Map<String, String>, Session> opener) {
        try {
            if (args.length < 4 || !NAME.equals(args[0])) {
                throw blocked("Usage: plan|apply INSTALLATION DESTINATION_SUBJECT [DIGEST] MEMBERSHIP_ID...");
            }
            String mode = args[1];
            String installation = env.getOrDefault("DEVLOG_STANDALONE_INSTALLATION_ID", "");
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[2])) {
                throw blocked("Standalone setup is disabled or the installation identity does not match.");
            }
            String issuer = env.get("KEYCLOAK_ISSUER_URI");
            if (!FirstProjectCommand.ISSUER.equals(issuer) || !CLIENT.equals(env.get("KEYCLOAK_AUDIENCE"))) {
                throw blocked("The configured standalone OIDC issuer or client does not match.");
            }
            String destination = args[3];
            boolean apply = "apply".equals(mode);
            if (!"plan".equals(mode) && !apply) {
                throw blocked("Mode must be plan or apply.");
            }
            int membersAt = apply ? 5 : 4;
            String digest = apply ? args[4] : null;
            if (apply && (args.length <= membersAt || !digest.matches("[0-9a-f]{64}"))) {
                throw blocked("apply requires the authorised plan digest and at least one membership.");
            }
            List<UUID> memberships = new ArrayList<>();
            for (int i = membersAt; i < args.length; i++) {
                memberships.add(parseMembership(args[i]));
            }
            if (apply) {
                // Identity is proven before any database session is opened.
                FirstProjectCommand.verifyIdentity(issuer, destination, input, clock, decode);
            }
            try (Session session = opener.apply(env)) {
                if (!apply) {
                    ProjectOwnerRecoveryService.Plan plan = session.transactions().execute(
                            status -> session.service().plan(installation, issuer, destination, memberships));
                    printPlan(out, plan);
                    return 0;
                }
                ProjectOwnerRecoveryService.Outcome outcome = session.transactions().execute(
                        status -> session.service().apply(installation, issuer, destination, memberships, digest));
                out.printf("%s ownership recovery (operation %s, plan %s).%n",
                        outcome.applied() ? "Applied" : "Already applied", outcome.operation(), outcome.digest());
            }
            return 0;
        } catch (FirstProjectProvisioning.Blocked exception) {
            err.println("Ownership recovery blocked: " + exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("Ownership recovery blocked: Core database operation failed. Check service readiness and retry the same request.");
        }
        return 1;
    }

    private static void printPlan(PrintStream out, ProjectOwnerRecoveryService.Plan plan) {
        out.printf("Plan digest: %s%n", plan.digest());
        out.printf("Destination: %s%n", plan.destination());
        for (ProjectOwnerRecoveryService.Change change : plan.changes()) {
            out.printf("Change: membership %s, project %s, previous owner %s%n",
                    change.membershipId(), change.projectId(), change.previousPrincipal());
        }
    }

    private static UUID parseMembership(String value) {
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException exception) {
            throw blocked("Membership identifiers must be UUIDs.");
        }
    }

    static Session open(Map<String, String> env) {
        PGSimpleDataSource dataSource = new PGSimpleDataSource();
        dataSource.setUrl(required(env, "DB_URL"));
        dataSource.setUser(required(env, "DB_USERNAME"));
        dataSource.setPassword(required(env, "DB_PASSWORD"));
        dataSource.setConnectTimeout(5);
        dataSource.setSocketTimeout(25);
        return sessionOf(dataSource);
    }

    static Session sessionOf(javax.sql.DataSource dataSource) {
        var service = new ProjectOwnerRecoveryService(new JdbcTemplate(dataSource));
        var transactions = new TransactionTemplate(new DataSourceTransactionManager(dataSource));
        return new Session() {
            @Override
            public ProjectOwnerRecoveryService service() {
                return service;
            }

            @Override
            public TransactionTemplate transactions() {
                return transactions;
            }

            @Override
            public void close() {
            }
        };
    }

    private static String required(Map<String, String> env, String name) {
        String value = env.get(name);
        if (value == null || value.isBlank()) {
            throw blocked("Missing Core database configuration: " + name + ".");
        }
        return value;
    }

    private static FirstProjectProvisioning.Blocked blocked(String message) {
        return new FirstProjectProvisioning.Blocked(message);
    }
}
