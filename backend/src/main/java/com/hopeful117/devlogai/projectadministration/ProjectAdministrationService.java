package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.retrieval.service.DocumentGitObjectReader;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.Collection;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * The one place where a project is followed, archived or deleted, for Claude, the shell and the web interface
 * (ADR-095 D4). It decides what an operation does and records it; each entrance decides who may ask.
 *
 * <p>Plain JDBC, because the shell command runs it without the Spring context: there, the caller opens the
 * transaction. {@link #apply} does everything in one transaction, so an operation is complete or absent.
 */
@Service
public class ProjectAdministrationService {
    /** Telemetry written while Claude works, including for this very operation: it cannot be part of the digest. */
    static final Set<String> VOLATILE_TABLES = Set.of("mcp_tool_events", "mcp_session_lifecycle_events");
    /** Append-only receipts, kept after a deletion. */
    static final Set<String> KEPT_TABLES = Set.of("project_administration_operations", "standalone_first_project",
            "project_owner_recovery_changes", "project_ownership_grant_changes", "ownership_recovery_authorizations");
    private static final Map<String, String> SHOWN = shownTables();
    private static final String OTHER = "other technical records";
    private static final Duration GIT_TIMEOUT = Duration.ofSeconds(5);

    private final JdbcTemplate db;
    private final Path workspaceRoot;

    public ProjectAdministrationService(
            JdbcTemplate db, @Value("${collection.workspace-root}") String workspaceRoot) {
        this.db = db;
        this.workspaceRoot = Path.of(workspaceRoot).toAbsolutePath().normalize();
    }

    /** Every project, or only the given slugs when {@code visibleSlugs} is not null. */
    @Transactional(readOnly = true)
    public List<ProjectOverview> list(Collection<String> visibleSlugs) {
        return db.queryForList("SELECT slug FROM projects ORDER BY slug", String.class).stream()
                .filter(slug -> visibleSlugs == null || visibleSlugs.contains(slug))
                .map(slug -> overview(slug, false))
                .toList();
    }

    @Transactional(readOnly = true)
    public ProjectOperationPlan plan(ProjectOperation operation, String slug, UUID sourceId) {
        return plan(operation, slug, sourceId, false);
    }

    /** Story 0329: what setting the roots of a repository would change. A null root is left as it is. */
    @Transactional(readOnly = true)
    public ProjectOperationPlan planRoots(String slug, UUID sourceId, DocumentRoots requested) {
        return planRoots(slug, sourceId, requested, false);
    }

    /**
     * Story 0329: never starts an index. The index being built for a root that is replaced is abandoned; the
     * complete one is kept and unused.
     */
    @Transactional
    public ProjectOperationResult applyRoots(String slug, UUID sourceId, DocumentRoots requested, String digest,
                                             AdministrationChannel channel, String principalId) {
        ProjectOperationPlan plan = planRoots(slug, sourceId, requested, true);
        if (!plan.digest().equals(digest)) {
            throw new ProjectAdministrationRefusedException(
                    "the project changed since it was shown. Ask again to see its current state.");
        }
        return execute(plan, channel, principalId);
    }

    private ProjectOperationPlan planRoots(String slug, UUID sourceId, DocumentRoots requested, boolean lock) {
        if (requested.adr() == null && requested.stories() == null) {
            throw new ProjectAdministrationRefusedException("no document root was given.");
        }
        ProjectOverview project = overview(slug, lock);
        ProjectOverview.Repository repository = repository(project, sourceId);
        String adr = changedRoot(repository, DocumentCorpus.ADR, requested.adr(), repository.adrRoot());
        String stories = changedRoot(repository, DocumentCorpus.ENGINEERING_STORY, requested.stories(),
                repository.storyRoot());
        String digest = sha256(String.join("\n",
                digest(ProjectOperation.SET_DOCUMENT_ROOTS, project, repository, Map.of()),
                repository.adrRoot(), repository.storyRoot(), String.valueOf(adr), String.valueOf(stories)));
        return new ProjectOperationPlan(ProjectOperation.SET_DOCUMENT_ROOTS, project, repository, Map.of(),
                adr != null || stories != null, digest, adr, stories);
    }

    /** The normalized root when it differs from the one in effect, otherwise null. */
    private String changedRoot(ProjectOverview.Repository repository, DocumentCorpus corpus, String requested,
                               String current) {
        if (requested == null) {
            return null;
        }
        String root;
        try {
            root = DocumentRoots.normalize(requested);
        } catch (IllegalArgumentException invalid) {
            throw new ProjectAdministrationRefusedException(invalid.getMessage() + ".");
        }
        if (root.equals(current)) {
            return null;
        }
        requireNoSymbolicLink(repository.id(), corpus, root);
        return root;
    }

    /**
     * Looks at the imported revision of the local copy. Without one, there is nothing to look at: every read of
     * the repository refuses a symbolic link too.
     */
    private void requireNoSymbolicLink(UUID sourceId, DocumentCorpus corpus, String root) {
        List<String> imported = db.queryForList("""
                SELECT ingested_revision FROM project_source_freshness
                 WHERE source_id = ? AND ingested_revision IS NOT NULL
                """, String.class, sourceId);
        if (imported.isEmpty() || !Files.isDirectory(workspaceRoot.resolve(sourceId.toString()))) {
            return;
        }
        DocumentGitObjectReader git = new DocumentGitObjectReader(workspaceRoot.toString());
        try {
            var commit = git.resolve(sourceId, imported.getFirst(), GIT_TIMEOUT);
            git.regularDirectory(commit, corpus, root, GIT_TIMEOUT);
        } catch (IllegalStateException unsafe) {
            throw new ProjectAdministrationRefusedException(
                    "the root \"" + root + "\" cannot be used: it is not a plain directory of the repository "
                            + "(a symbolic link, or a file), or the local copy could not be read.");
        }
    }

    private static ProjectOverview.Repository repository(ProjectOverview project, UUID sourceId) {
        return project.repositories().stream().filter(item -> item.id().equals(sourceId)).findFirst()
                .orElseThrow(() -> new ProjectAdministrationRefusedException(
                        "this repository does not belong to the project."));
    }

    /** Applies an operation shown to a person, unless the project changed since: {@code digest} is mandatory. */
    @Transactional
    public ProjectOperationResult apply(ProjectOperation operation, String slug, UUID sourceId, String digest,
                                        boolean acceptedKnowledgeConfirmed, AdministrationChannel channel,
                                        String principalId) {
        ProjectOperationPlan plan = plan(operation, slug, sourceId, true);
        if (!plan.digest().equals(digest)) {
            throw new ProjectAdministrationRefusedException(
                    "the project changed since it was shown. Ask again to see its current state.");
        }
        if (operation == ProjectOperation.DELETE && !acceptedKnowledgeConfirmed) {
            requireNoAcceptedKnowledge(plan);
        }
        return execute(plan, channel, principalId);
    }

    /** The web interface has its own confirmation and has already checked the owner. */
    @Transactional
    public ProjectOperationResult applyForOwner(ProjectOperation operation, String slug, UUID sourceId,
                                                String principalId) {
        return execute(plan(operation, slug, sourceId, true), AdministrationChannel.WEB, principalId);
    }

    public static void requireNoAcceptedKnowledge(ProjectOperationPlan plan) {
        if (plan.project().acceptedKnowledge() > 0) {
            throw new ProjectAdministrationRefusedException("this project holds " + plan.project().acceptedKnowledge()
                    + " accepted knowledge item(s). It can be archived here; deleting it is only possible with "
                    + "\"compose.sh projects delete\" or by its owner in the DevLog web interface.");
        }
    }

    private ProjectOperationPlan plan(ProjectOperation operation, String slug, UUID sourceId, boolean lock) {
        ProjectOverview project = overview(slug, lock);
        ProjectOverview.Repository repository = null;
        if (operation == ProjectOperation.SET_DOCUMENT_ROOTS) {
            throw new ProjectAdministrationRefusedException("the document roots are set from Claude.");
        }
        if (operation.concernsSource()) {
            repository = repository(project, sourceId);
        }
        Map<String, Long> rows = operation == ProjectOperation.DELETE ? rowsByTable(project.id()) : Map.of();
        return new ProjectOperationPlan(operation, project, repository, inventory(rows),
                changes(operation, project, repository), digest(operation, project, repository, rows));
    }

    private static boolean changes(ProjectOperation operation, ProjectOverview project,
                                   ProjectOverview.Repository repository) {
        return switch (operation) {
            case FOLLOW_SOURCE -> !repository.active();
            case UNFOLLOW_SOURCE -> repository.active();
            case ARCHIVE -> !"ARCHIVED".equals(project.status());
            case REACTIVATE -> !"ACTIVE".equals(project.status());
            case OPEN_TO_AGENT -> !project.agentAccess();
            case CLOSE_TO_AGENT -> project.agentAccess();
            case DELETE -> true;
            case SET_DOCUMENT_ROOTS -> throw new IllegalStateException("roots have their own plan");
        };
    }

    private ProjectOperationResult execute(ProjectOperationPlan plan, AdministrationChannel channel,
                                           String principalId) {
        ProjectOverview project = plan.project();
        if (!plan.changes()) {
            return new ProjectOperationResult(plan.operation(), project.slug(), null, false, List.of());
        }
        switch (plan.operation()) {
            case FOLLOW_SOURCE, UNFOLLOW_SOURCE -> db.update(
                    "UPDATE sources SET active = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    plan.operation() == ProjectOperation.FOLLOW_SOURCE, plan.repository().id());
            case ARCHIVE, REACTIVATE -> db.update(
                    "UPDATE projects SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    plan.operation() == ProjectOperation.ARCHIVE ? "ARCHIVED" : "ACTIVE", project.id());
            case OPEN_TO_AGENT -> db.update("INSERT INTO project_agent_access (project_id) VALUES (?)", project.id());
            case CLOSE_TO_AGENT -> db.update("DELETE FROM project_agent_access WHERE project_id = ?", project.id());
            case DELETE -> deleteRows(project.id());
            case SET_DOCUMENT_ROOTS -> setRoots(plan);
        }
        UUID operationId = UUID.randomUUID();
        db.update("""
                INSERT INTO project_administration_operations
                    (operation_id, operation, project_id, project_slug, source_id, channel, principal_id, inventory)
                VALUES (?, ?, ?, ?, ?, ?, ?, CAST(? AS jsonb))
                """, operationId, plan.operation().name(), project.id(), project.slug(),
                plan.repository() == null ? null : plan.repository().id(), channel.name(), principalId,
                json(plan.inventory()));
        return new ProjectOperationResult(plan.operation(), project.slug(), operationId, true,
                plan.operation() == ProjectOperation.DELETE ? remainingCopies(project) : List.of());
    }

    /** The column is written only for a root that changes: a never configured one stays NULL. */
    private void setRoots(ProjectOperationPlan plan) {
        UUID source = plan.repository().id();
        db.update("""
                UPDATE sources SET adr_root = COALESCE(?, adr_root), story_root = COALESCE(?, story_root),
                       updated_at = CURRENT_TIMESTAMP
                 WHERE id = ?
                """, plan.newAdrRoot(), plan.newStoryRoot(), source);
        if (plan.newAdrRoot() != null) {
            abandonCandidate(source, DocumentCorpus.ADR);
        }
        if (plan.newStoryRoot() != null) {
            abandonCandidate(source, DocumentCorpus.ENGINEERING_STORY);
        }
    }

    /** The checkpoint row is locked first, as by every writer of a generation. */
    private void abandonCandidate(UUID source, DocumentCorpus corpus) {
        db.queryForList("SELECT 1 FROM project_source_freshness WHERE source_id = ? FOR UPDATE", source);
        db.update("""
                UPDATE retrieval_indexing_queue SET status = 'STALE', last_error = 'Generation was superseded'
                 WHERE status = 'PENDING' AND generation_id IN
                       (SELECT generation_id FROM retrieval_corpus_generations
                         WHERE source_repository_id = ? AND corpus = ? AND role = 'CANDIDATE')
                """, source, corpus.name());
        db.update("""
                UPDATE retrieval_corpus_generations SET role = 'SUPERSEDED'
                 WHERE source_repository_id = ? AND corpus = ? AND role = 'CANDIDATE'
                """, source, corpus.name());
    }

    /**
     * Most tables follow the project by cascade. The others are removed first, in one order: rows that point to the
     * project without a cascade, then the Story operations, whose two references to each other need one statement.
     */
    private void deleteRows(UUID project) {
        db.update("""
                DELETE FROM live_evaluation_authorizations WHERE preparation_id IN
                    (SELECT id FROM live_evaluation_preparations WHERE project_id = ?)
                """, project);
        db.update("DELETE FROM live_evaluation_preparations WHERE project_id = ?", project);
        db.update("""
                DELETE FROM ai_task_callback_rejections WHERE ai_task_id IN
                    (SELECT t.id FROM ai_tasks t JOIN analyses a ON a.id = t.analysis_id WHERE a.project_id = ?)
                """, project);
        db.update("""
                WITH RECURSIVE operations(id) AS (
                    SELECT o.operation_id FROM story_context_operations o
                     WHERE o.ai_task_id IN (SELECT t.id FROM ai_tasks t JOIN analyses a ON a.id = t.analysis_id
                                             WHERE a.project_id = ?)
                        OR o.query_understanding_execution_id IN
                               (SELECT id FROM query_understanding_executions WHERE project_id = ?)
                        OR o.operation_id IN (SELECT story_context_operation_id FROM query_understanding_executions
                                               WHERE project_id = ?)
                    UNION
                    SELECT o.operation_id FROM story_context_operations o
                      JOIN operations known ON known.id = o.confirmed_ambiguous_operation_id
                ), executions AS (
                    DELETE FROM query_understanding_executions WHERE project_id = ?
                )
                DELETE FROM story_context_operations WHERE operation_id IN (SELECT id FROM operations)
                """, project, project, project, project);
        if (db.update("DELETE FROM projects WHERE id = ?", project) != 1) {
            throw new ProjectAdministrationRefusedException("the project no longer exists.");
        }
    }

    /** The lock makes concurrent writers of this project wait, then fail or see the result. */
    private ProjectOverview overview(String slug, boolean lock) {
        List<ProjectOverview> found = db.query("""
                SELECT p.id, p.slug, p.name, p.status,
                       EXISTS (SELECT 1 FROM project_memberships m
                                WHERE m.project_id = p.id AND m.role = 'PROJECT_OWNER') AS has_owner,
                       EXISTS (SELECT 1 FROM project_agent_access a WHERE a.project_id = p.id) AS agent_access,
                       (SELECT count(*) FROM insights i WHERE i.project_id = p.id)
                     + (SELECT count(*) FROM decisions d WHERE d.project_id = p.id)
                     + (SELECT count(*) FROM engineering_events e WHERE e.project_id = p.id) AS knowledge
                  FROM projects p WHERE p.slug = ?
                """ + (lock ? "FOR UPDATE OF p" : ""), (row, index) -> new ProjectOverview(
                row.getObject("id", UUID.class), row.getString("slug"), row.getString("name"),
                row.getString("status"), row.getBoolean("has_owner"), row.getLong("knowledge"),
                row.getBoolean("agent_access"),
                repositories(row.getObject("id", UUID.class), row.getString("status"))), slug);
        if (found.isEmpty()) {
            throw new ProjectAdministrationRefusedException("no project has this slug. It may already be deleted.");
        }
        return found.getFirst();
    }

    private List<ProjectOverview.Repository> repositories(UUID project, String status) {
        return db.query("""
                SELECT id, name, repository_url, active, adr_root, story_root FROM sources WHERE project_id = ? ORDER BY created_at, id
                """, (row, index) -> new ProjectOverview.Repository(
                row.getObject("id", UUID.class), row.getString("name"),
                row.getString("repository_url").replaceFirst("://[^/@]*@", "://"),
                row.getBoolean("active"), row.getBoolean("active") && !"ARCHIVED".equals(status),
                Objects.requireNonNullElse(row.getString("adr_root"), DocumentCorpus.ADR.root()),
                Objects.requireNonNullElse(row.getString("story_root"), DocumentCorpus.ENGINEERING_STORY.root())),
                project);
    }

    /** Every table holding rows of a project carries its {@code project_id}, or belongs to a row that does. */
    private Map<String, Long> rowsByTable(UUID project) {
        List<String> tables = db.queryForList("""
                SELECT c.table_name FROM information_schema.columns c
                  JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name
                 WHERE c.table_schema = 'public' AND c.column_name = 'project_id' AND t.table_type = 'BASE TABLE'
                """, String.class);
        Map<String, Long> rows = new TreeMap<>();
        for (String table : tables) {
            if (!VOLATILE_TABLES.contains(table) && !KEPT_TABLES.contains(table)) {
                rows.put(table, db.queryForObject(
                        "SELECT count(*) FROM \"" + table + "\" WHERE project_id = ?", Long.class, project));
            }
        }
        return rows;
    }

    private static Map<String, Long> inventory(Map<String, Long> rows) {
        Map<String, Long> inventory = new LinkedHashMap<>();
        if (rows.isEmpty()) {
            return inventory;
        }
        SHOWN.forEach((table, label) -> inventory.put(label, rows.getOrDefault(table, 0L)));
        inventory.put(OTHER, rows.entrySet().stream().filter(entry -> !SHOWN.containsKey(entry.getKey()))
                .mapToLong(Map.Entry::getValue).sum());
        return inventory;
    }

    private static Map<String, String> shownTables() {
        Map<String, String> shown = new LinkedHashMap<>();
        shown.put("insights", "insights");
        shown.put("decisions", "decisions");
        shown.put("engineering_events", "engineering events");
        shown.put("engineering_stories", "Stories");
        shown.put("project_human_context_inputs", "notes");
        shown.put("milestones", "milestones");
        shown.put("challenges", "challenges");
        shown.put("artifacts", "artifacts");
        shown.put("documentations", "documents");
        shown.put("validatable_proposals", "proposals");
        shown.put("analyses", "analyses");
        shown.put("generated_deliverables", "deliverables");
        shown.put("project_commits", "imported commits");
        shown.put("sources", "repositories");
        shown.put("project_memberships", "members");
        return shown;
    }

    private static String digest(ProjectOperation operation, ProjectOverview project,
                                 ProjectOverview.Repository repository, Map<String, Long> rows) {
        String state = "%s|%s|%s|%s|%s|%s|%s|%s|%s".formatted(operation, project.id(), project.status(), project.name(),
                project.acceptedKnowledge(), project.agentAccess(),
                project.repositories().stream().map(item -> item.id() + "=" + item.active())
                        .collect(Collectors.joining(",")),
                repository == null ? "" : repository.id(), new TreeMap<>(rows));
        return sha256(state);
    }

    static String sha256(String state) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(state.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    private List<String> remainingCopies(ProjectOverview project) {
        return project.repositories().stream().map(item -> workspaceRoot.resolve(item.id().toString()))
                .filter(Files::isDirectory).map(Path::toString).toList();
    }

    /** Labels are the constants above and values are numbers: nothing needs escaping. */
    private static String json(Map<String, Long> inventory) {
        return inventory.entrySet().stream().map(entry -> "\"" + entry.getKey() + "\":" + entry.getValue())
                .collect(Collectors.joining(",", "{", "}"));
    }
}
