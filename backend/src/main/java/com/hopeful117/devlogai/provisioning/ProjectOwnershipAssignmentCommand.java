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

import java.io.InputStream;
import java.io.PrintStream;
import java.time.Clock;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.function.BiFunction;

/**
 * Operator-only assignment of an initial project owner to existing ownerless projects. Two steps,
 * both local to the Core container: {@code plan} (read-only, prints the digest to authorise) and
 * {@code apply} (requires a fresh ID token of the destination on stdin and the exact digest).
 * No HTTP endpoint is exposed and no Keycloak admin credential is used.
 */
public final class ProjectOwnershipAssignmentCommand {
    public static final String NAME = "assign-project-owner";
    private static final String CLIENT = "devlog-core";

    private ProjectOwnershipAssignmentCommand() {
    }

    public static int run(String[] args) {
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        return invoke(args, System.getenv(), System.in, System.out, System.err, Clock.systemUTC(),
                (issuer, token) -> JwtDecoders.fromIssuerLocation(issuer).decode(token));
    }

    static int invoke(String[] args, Map<String, String> env, InputStream input, PrintStream out, PrintStream err,
                      Clock clock, BiFunction<String, String, Jwt> decode) {
        try {
            if (args.length < 4 || !NAME.equals(args[0])) {
                throw blocked("Usage: plan|apply INSTALLATION DESTINATION_SUBJECT [DIGEST] PROJECT_ID...");
            }
            String mode = args[1];
            boolean apply = "apply".equals(mode);
            if (!"plan".equals(mode) && !apply) {
                throw blocked("Mode must be plan or apply.");
            }
            String installation = env.getOrDefault("DEVLOG_STANDALONE_INSTALLATION_ID", "");
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[2])) {
                throw blocked("Standalone setup is disabled or the installation identity does not match.");
            }
            String issuer = env.get("KEYCLOAK_ISSUER_URI");
            if (!FirstProjectCommand.ISSUER.equals(issuer) || !CLIENT.equals(env.get("KEYCLOAK_AUDIENCE"))) {
                throw blocked("The configured standalone OIDC issuer or client does not match.");
            }
            String destination = args[3];
            int projectsAt = apply ? 5 : 4;
            String digest = apply ? args[4] : null;
            if (apply && (args.length <= projectsAt || !digest.matches("[0-9a-f]{64}"))) {
                throw blocked("apply requires the authorised plan digest and at least one project.");
            }
            List<UUID> projects = new ArrayList<>();
            for (int i = projectsAt; i < args.length; i++) {
                try {
                    projects.add(UUID.fromString(args[i]));
                } catch (IllegalArgumentException exception) {
                    throw blocked("Project identifiers must be UUIDs.");
                }
            }
            if (apply) {
                // Recipient identity is proven before any database session is opened.
                FirstProjectCommand.verifyIdentity(issuer, destination, input, clock, decode);
            }
            javax.sql.DataSource source = dataSource(env);
            TransactionTemplate transactions = new TransactionTemplate(new DataSourceTransactionManager(source));
            ProjectOwnershipAssignmentService service = new ProjectOwnershipAssignmentService(new JdbcTemplate(source));
            if (!apply) {
                ProjectOwnershipAssignmentService.Plan plan = transactions.execute(
                        status -> service.plan(installation, issuer, destination, projects));
                printPlan(out, plan);
                return 0;
            }
            ProjectOwnershipAssignmentService.Outcome outcome = transactions.execute(
                    status -> service.apply(installation, issuer, destination, projects, digest));
            out.printf("%s project owner assignment (operation %s, plan %s).%n",
                    outcome.applied() ? "Applied" : "Already applied", outcome.operation(), outcome.digest());
            return 0;
        } catch (FirstProjectProvisioning.Blocked exception) {
            err.println("Ownership assignment blocked: " + exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("Ownership assignment blocked: Core database operation failed. Check service readiness and retry the same request.");
        }
        return 1;
    }

    private static void printPlan(PrintStream out, ProjectOwnershipAssignmentService.Plan plan) {
        out.printf("Plan digest: %s%n", plan.digest());
        out.printf("Destination: %s%n", plan.destination());
        for (ProjectOwnershipAssignmentService.Change change : plan.changes()) {
            out.printf("  project %s: %s%s%n", change.projectId(), change.action(),
                    change.previousRole() == null ? "" : " (from " + change.previousRole() + ")");
        }
    }

    private static PGSimpleDataSource dataSource(Map<String, String> env) {
        PGSimpleDataSource dataSource = new PGSimpleDataSource();
        dataSource.setUrl(required(env, "DB_URL"));
        dataSource.setUser(required(env, "DB_USERNAME"));
        dataSource.setPassword(required(env, "DB_PASSWORD"));
        dataSource.setConnectTimeout(5);
        dataSource.setSocketTimeout(25);
        return dataSource;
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
