package com.hopeful117.devlogai.projectadministration;

import ch.qos.logback.classic.Level;
import com.hopeful117.devlogai.collection.workspace.ProcessGitCommandExecutor;
import org.postgresql.ds.PGSimpleDataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.io.PrintStream;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * Operator entrance to {@link ProjectAdministrationService}, local to the Core container (ADR-095 D3): {@code list},
 * {@code plan} (read-only) and {@code apply}. {@code compose.sh projects} shows the plan and asks for the
 * confirmations between the last two. No HTTP endpoint, no token.
 */
public final class ProjectAdministrationCommand {
    public static final String NAME = "projects";
    static final String PRINCIPAL = "standalone-operator";
    private static final String KNOWLEDGE_CONFIRMED = "--accepted-knowledge-confirmed";
    private static final Set<String> MODES = Set.of("list", "plan", "apply", "plan-creation", "apply-creation");

    private ProjectAdministrationCommand() {
    }

    public static int run(String[] args) {
        if (LoggerFactory.getLogger(Logger.ROOT_LOGGER_NAME) instanceof ch.qos.logback.classic.Logger root) {
            root.setLevel(Level.OFF);
        }
        return invoke(args, System.getenv(), System.out, System.err);
    }

    static int invoke(String[] args, Map<String, String> env, PrintStream out, PrintStream err) {
        try {
            String installation = env.getOrDefault("DEVLOG_STANDALONE_INSTALLATION_ID", "");
            if (args.length < 3 || !NAME.equals(args[0]) || !MODES.contains(args[1])) {
                throw refused("usage: projects list|plan|apply INSTALLATION [OPERATION SLUG SOURCE_ID|- [DIGEST ["
                        + KNOWLEDGE_CONFIRMED + "]]] | plan-creation|apply-creation INSTALLATION NAME URL BRANCH|- "
                        + "[DIGEST]");
            }
            if (!installation.matches("devlog-[0-9a-f]{16}") || !installation.equals(args[2])) {
                throw refused("this is not the expected standalone installation.");
            }
            PGSimpleDataSource source = dataSource(env);
            TransactionTemplate transactions = new TransactionTemplate(new DataSourceTransactionManager(source));
            ProjectAdministrationService service = new ProjectAdministrationService(
                    new JdbcTemplate(source), required(env, "COLLECTION_WORKSPACE_ROOT"));
            if (args[1].endsWith("-creation")) {
                create(args, env, out, new JdbcTemplate(source), transactions);
                return 0;
            }
            Set<String> listed = Arrays.stream(env.getOrDefault("KEYCLOAK_MCP_AGENT_PROJECTS", "").split(","))
                    .map(String::strip).collect(Collectors.toSet());
            if ("list".equals(args[1])) {
                requireCount(args, 3, 3);
                printList(out, transactions.execute(status -> service.list(null)), listed);
                return 0;
            }
            boolean apply = "apply".equals(args[1]);
            requireCount(args, apply ? 7 : 6, apply ? 8 : 6);
            boolean knowledgeConfirmed = args.length == 8;
            if (knowledgeConfirmed && !KNOWLEDGE_CONFIRMED.equals(args[7])) {
                throw refused("unknown option.");
            }
            ProjectOperation operation = operation(args[3]);
            UUID repository = "-".equals(args[5]) ? null : uuid(args[5]);
            if (!apply) {
                printPlan(out, transactions.execute(status -> service.plan(operation, args[4], repository)), listed);
                return 0;
            }
            ProjectOperationResult result = transactions.execute(status -> service.apply(operation, args[4],
                    repository, args[6], knowledgeConfirmed, AdministrationChannel.SHELL, PRINCIPAL));
            printResult(out, result);
            return 0;
        } catch (ProjectAdministrationRefusedException exception) {
            err.println(exception.getMessage());
        } catch (RuntimeException exception) {
            err.println("The operation failed. It is complete or absent: check with \"projects list\".");
        }
        return 1;
    }

    /** The remote is read before the transaction. The operator may use any https host (ADR-096 D4). */
    private static void create(String[] args, Map<String, String> env, PrintStream out, JdbcTemplate db,
                               TransactionTemplate transactions) {
        boolean apply = "apply-creation".equals(args[1]);
        requireCount(args, apply ? 7 : 6, apply ? 7 : 6);
        ProjectCreationService service = new ProjectCreationService(db, new ProcessGitCommandExecutor(),
                required(env, "COLLECTION_WORKSPACE_ROOT"),
                Boolean.parseBoolean(env.getOrDefault("REPOSITORY_OBSERVATION_ENABLED", "true")),
                Boolean.parseBoolean(env.getOrDefault("RETRIEVAL_ADR_INDEXING_ENABLED", "false")),
                env.getOrDefault("KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS", ""));
        ProjectCreation creation = new ProjectCreation(args[3], null, args[4], "-".equals(args[5]) ? null : args[5]);
        if (!apply) {
            printCreation(out, service.plan(creation, true));
            return;
        }
        ProjectCreationResult result = transactions.execute(status ->
                service.apply(creation, true, args[6], AdministrationChannel.SHELL, PRINCIPAL));
        out.printf("%s: created (operation %s).%n%s%n", result.projectSlug(), result.operationId(), result.followed()
                ? "The first import starts at the next pass of the follow-up, in about five minutes."
                : "The automatic follow-up is off: ask Claude to synchronise the history of this project.");
    }

    /** The last three lines are read by compose.sh. */
    private static void printCreation(PrintStream out, ProjectCreationPlan plan) {
        out.printf("Operation: CREATE%nProject: %s (%s)%nRepository: %s%nBranch: %s, currently at %s%n"
                        + "Owner: the owner of %s%nClaude will be able to read this project.%n",
                line(plan.name()), plan.slug(), plan.repositoryUrl(), plan.branch(), plan.revision().substring(0, 12),
                String.join(", ", plan.ownerProjects()));
        if (plan.decisionsOpen()) {
            out.println("Claude will also be able to submit decisions that you confirm: this slug is in a setting.");
        }
        out.println(plan.followed() ? "The repository will be followed." : "The automatic follow-up is off.");
        if (plan.adrExtractsSent()) {
            out.println("Extracts of its ADRs may be sent to the embedding provider.");
        }
        out.printf("slug=%s%nbranch=%s%ndigest=%s%n", plan.slug(), plan.branch(), plan.digest());
    }

    private static void printList(PrintStream out, List<ProjectOverview> projects, Set<String> listed) {
        for (ProjectOverview project : projects) {
            out.printf("%s  [%s]%s%s  accepted knowledge: %d%n", line(project.slug()), project.status(),
                    project.hasOwner() ? "" : "  no owner",
                    project.agentAccess() || listed.contains(project.slug()) ? "  open to Claude" : "", project.acceptedKnowledge());
            project.repositories().forEach(item -> out.printf("    %s  %s  %s%n", item.id(),
                    item.followed() ? "followed    " : "not followed", line(item.url())));
        }
        out.printf("%d project(s).%n", projects.size());
    }

    /** The last three lines are read by compose.sh. */
    private static void printPlan(PrintStream out, ProjectOperationPlan plan, Set<String> listed) {
        out.printf("Operation: %s%nProject: %s (%s), %s%s%n", plan.operation(), line(plan.project().name()),
                line(plan.project().slug()), plan.project().status(), plan.project().hasOwner() ? "" : ", no owner");
        plan.project().repositories().stream()
                .filter(item -> plan.repository() == null || item.id().equals(plan.repository().id()))
                .forEach(item -> out.printf("Repository: %s%n", line(item.url())));
        plan.inventory().forEach((label, count) -> {
            if (count > 0) {
                out.printf("  %s: %d%n", label, count);
            }
        });
        if (plan.operation().operatorOnly() && listed.contains(plan.project().slug())) {
            out.println("Note: this project is also in KEYCLOAK_MCP_AGENT_PROJECTS. It stays open to Claude until you "
                    + "edit that setting and recreate Core.");
        }
        out.printf("accepted-knowledge=%d%nchanges=%s%ndigest=%s%n",
                plan.project().acceptedKnowledge(), plan.changes(), plan.digest());
    }

    private static void printResult(PrintStream out, ProjectOperationResult result) {
        if (!result.changed()) {
            out.printf("%s: already in this state, nothing changed.%n", result.projectSlug());
            return;
        }
        out.printf("%s: %s done (operation %s).%n", result.projectSlug(), result.operation(), result.operationId());
        result.remainingCopies().forEach(path ->
                out.printf("A local copy of the repository remains in the Core container: %s%n", path));
    }

    /** Stored text cannot add lines or control characters to what the operator reads. */
    private static String line(String stored) {
        return stored.replaceAll("[\\p{C}\\p{Z}\\s]+", " ").strip();
    }

    private static ProjectOperation operation(String value) {
        try {
            return ProjectOperation.valueOf(value);
        } catch (IllegalArgumentException exception) {
            throw refused("unknown operation.");
        }
    }

    private static UUID uuid(String value) {
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException exception) {
            throw refused("the repository identifier is not a UUID. Use \"projects list\".");
        }
    }

    private static void requireCount(String[] args, int minimum, int maximum) {
        if (args.length < minimum || args.length > maximum) {
            throw refused("unexpected number of arguments.");
        }
    }

    private static PGSimpleDataSource dataSource(Map<String, String> env) {
        PGSimpleDataSource dataSource = new PGSimpleDataSource();
        dataSource.setUrl(required(env, "DB_URL"));
        dataSource.setUser(required(env, "DB_USERNAME"));
        dataSource.setPassword(required(env, "DB_PASSWORD"));
        dataSource.setConnectTimeout(5);
        dataSource.setSocketTimeout(120);
        return dataSource;
    }

    private static String required(Map<String, String> env, String name) {
        String value = env.get(name);
        if (value == null || value.isBlank()) {
            throw refused("missing Core configuration " + name + ".");
        }
        return value;
    }

    private static ProjectAdministrationRefusedException refused(String message) {
        return new ProjectAdministrationRefusedException(message);
    }
}
