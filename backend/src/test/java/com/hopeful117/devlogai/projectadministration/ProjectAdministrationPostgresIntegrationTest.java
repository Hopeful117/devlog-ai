package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.core.io.ClassPathResource;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.containers.PostgreSQLContainer;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;

import static com.hopeful117.devlogai.projectadministration.AdministrationChannel.CLIENT_CONFIRMED;
import static com.hopeful117.devlogai.projectadministration.AdministrationChannel.SHELL;
import static com.hopeful117.devlogai.projectadministration.ProjectOperation.ARCHIVE;
import static com.hopeful117.devlogai.projectadministration.ProjectOperation.DELETE;
import static com.hopeful117.devlogai.projectadministration.ProjectOperation.FOLLOW_SOURCE;
import static com.hopeful117.devlogai.projectadministration.ProjectOperation.REACTIVATE;
import static com.hopeful117.devlogai.projectadministration.ProjectOperation.UNFOLLOW_SOURCE;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

@SpringBootTest
@Testcontainers
class ProjectAdministrationPostgresIntegrationTest {
    private static final String INSTALLATION = "devlog-0123456789abcdef";
    private static final UUID LINKED_SOURCE = UUID.fromString("f2ab5fb2-18da-8b84-623f-45579aa4ba11");

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @TempDir
    static Path workspaces;

    @DynamicPropertySource
    static void workspace(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", workspaces::toString);
    }

    @Autowired
    private JdbcTemplate db;
    @Autowired
    private TransactionTemplate transactions;
    @Autowired
    private ProjectAdministrationService administration;
    @Autowired
    private SourceRepository sources;
    @Autowired
    private RetrievalCorpusGenerationRepository generations;

    @BeforeEach
    void emptyInstallation() {
        // The fixture reuses its identifiers, which a real installation never does.
        db.execute("TRUNCATE project_administration_operations");
        for (String slug : db.queryForList("SELECT slug FROM projects", String.class)) {
            administration.applyForOwner(DELETE, slug, null, "cleanup");
        }
        db.execute("TRUNCATE project_administration_operations");
    }

    @Test
    void deletesEveryRowOfTheProjectAndNothingElse() throws Exception {
        UUID retained = project("retained", "ACTIVE");
        UUID retainedSource = source(retained);
        UUID receipt = UUID.randomUUID();
        insertEveryLinkedRow();
        Map<String, Long> before = linkedRows();
        assertThat(before).as("rows-in-every-linked-table.sql must cover every table linked to a project")
                .allSatisfy((table, count) -> assertThat(count).as(table).isPositive());
        db.update("INSERT INTO project_ownership_grants (operation_id, grant_kind, destination_principal_id, "
                + "actor_principal_id, actor_kind) VALUES (?, 'CREATION', 'p', 'p', 'HUMAN_CREATOR')", receipt);
        Files.createDirectories(workspaces.resolve(LINKED_SOURCE.toString()));

        ProjectOperationPlan plan = administration.plan(DELETE, "linked-project", null);
        assertThat(plan.project().acceptedKnowledge()).isEqualTo(3);
        assertThat(plan.project().repositories()).singleElement().satisfies(item ->
                assertThat(item.url()).isEqualTo("https://example.test/linked.git"));
        assertThat(plan.inventory()).containsEntry("insights", 1L).containsEntry("engineering events", 1L)
                .containsEntry("imported commits", 1L).containsEntry("repositories", 1L);
        assertThat(plan.inventory().get("other technical records")).isPositive();

        ProjectOperationResult result = administration.apply(
                DELETE, "linked-project", null, plan.digest(), true, SHELL, "operator");

        assertThat(result.remainingCopies()).containsExactly(workspaces.resolve(LINKED_SOURCE.toString()).toString());
        assertThat(linkedRows()).allSatisfy((table, count) -> assertThat(count).as(table)
                .isEqualTo(table.equals("projects") || table.equals("sources") ? 1L : 0L));
        assertThat(db.queryForList("SELECT id FROM sources", UUID.class)).containsExactly(retainedSource);
        assertThat(db.queryForObject("SELECT count(*) FROM project_ownership_grants WHERE operation_id = ?",
                Long.class, receipt)).isEqualTo(1);
        assertThat(db.queryForMap("SELECT operation, project_slug, channel, principal_id, "
                + "inventory ->> 'insights' AS insights FROM project_administration_operations "
                + "WHERE operation_id = ?", result.operationId()))
                .containsEntry("operation", "DELETE").containsEntry("project_slug", "linked-project")
                .containsEntry("channel", "SHELL").containsEntry("principal_id", "operator")
                .containsEntry("insights", "1");
    }

    @Test
    void acceptedKnowledgeStopsADeletionThatDidNotConfirmIt() {
        insertEveryLinkedRow();
        Map<String, Long> before = linkedRows();
        String digest = administration.plan(DELETE, "linked-project", null).digest();

        assertThatThrownBy(() -> administration.apply(
                DELETE, "linked-project", null, digest, false, CLIENT_CONFIRMED, "agent"))
                .isInstanceOf(ProjectAdministrationRefusedException.class)
                .hasMessageContaining("Nothing was changed").hasMessageContaining("3 accepted knowledge");
        assertThat(linkedRows()).isEqualTo(before);
    }

    @Test
    void aDeletionThatFailsHalfwayLeavesEverything() {
        insertEveryLinkedRow();
        Map<String, Long> before = linkedRows();
        long records = records();
        db.execute("CREATE TABLE blocks_deletion (project UUID REFERENCES projects(id))");
        try {
            db.update("INSERT INTO blocks_deletion SELECT id FROM projects");
            String digest = administration.plan(DELETE, "linked-project", null).digest();
            assertThatThrownBy(() -> administration.apply(
                    DELETE, "linked-project", null, digest, true, SHELL, "operator"))
                    .isInstanceOf(DataIntegrityViolationException.class);
        } finally {
            db.execute("DROP TABLE blocks_deletion");
        }
        assertThat(linkedRows()).isEqualTo(before);
        assertThat(records()).isEqualTo(records);
    }

    @Test
    void refusesAStateOtherThanTheOneShownAndNeverRepeatsAnOperation() {
        UUID project = project("obsolete", "ACTIVE");
        UUID source = source(project);
        long records = records();
        String shown = administration.plan(DELETE, "obsolete", null).digest();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, 'someone', ?, 'PROJECT_OWNER')", UUID.randomUUID(), project);

        assertThatThrownBy(() -> client(DELETE, "obsolete", null, shown)).hasMessageContaining("changed since");
        assertThatThrownBy(() -> client(DELETE, "obsolete", null, null)).hasMessageContaining("changed since");
        assertThatThrownBy(() -> client(ARCHIVE, "obsolete", null, shown)).hasMessageContaining("changed since");
        assertThatThrownBy(() -> administration.plan(UNFOLLOW_SOURCE, "obsolete", UUID.randomUUID()))
                .hasMessageContaining("does not belong");
        assertThat(records()).isEqualTo(records);

        String current = administration.plan(DELETE, "obsolete", null).digest();
        assertThat(client(DELETE, "obsolete", null, current).changed()).isTrue();
        assertThatThrownBy(() -> client(DELETE, "obsolete", null, current)).hasMessageContaining("already be deleted");
        assertThat(records()).isEqualTo(records + 1);
        assertThat(sources.findById(source)).isEmpty();
    }

    @Test
    void telemetryOfTheCallItselfDoesNotInvalidateTheConfirmation() {
        insertEveryLinkedRow();
        String shown = administration.plan(DELETE, "linked-project", null).digest();
        for (String table : ProjectAdministrationService.VOLATILE_TABLES) {
            db.update("DELETE FROM " + table);
        }
        assertThat(administration.plan(DELETE, "linked-project", null).digest()).isEqualTo(shown);
    }

    @Test
    void anArchivedProjectIsNoLongerFollowedAndReactivationResumesIt() {
        insertEveryLinkedRow();
        db.update("UPDATE retrieval_corpus_generations SET role = 'CANDIDATE', status = 'INCOMPLETE', "
                + "next_attempt_at = now() - interval '1 hour'");
        assertFollowed(true);

        assertThat(client(ARCHIVE, "linked-project", null).changed()).isTrue();
        assertFollowed(false);
        long records = records();
        assertThat(client(ARCHIVE, "linked-project", null))
                .isEqualTo(new ProjectOperationResult(ARCHIVE, "linked-project", null, false, List.of()));
        assertThat(records()).isEqualTo(records);

        client(REACTIVATE, "linked-project", null);
        assertFollowed(true);
        client(UNFOLLOW_SOURCE, "linked-project", LINKED_SOURCE);
        assertFollowed(false);
        client(FOLLOW_SOURCE, "linked-project", LINKED_SOURCE);
        assertFollowed(true);
        assertThat(records()).isEqualTo(records + 3);
    }

    @Test
    void recordsCannotBeChangedOrRemoved() {
        project("recorded", "ACTIVE");
        client(ARCHIVE, "recorded", null);
        assertThatThrownBy(() -> db.update("DELETE FROM project_administration_operations"))
                .isInstanceOf(DataAccessException.class).hasMessageContaining("append-only");
        assertThatThrownBy(() -> db.update("UPDATE project_administration_operations SET principal_id = 'x'"))
                .isInstanceOf(DataAccessException.class).hasMessageContaining("append-only");
    }

    @Test
    void theShellCommandPlansThenAppliesExactlyThatPlan() {
        project("other", "ARCHIVED");
        insertEveryLinkedRow();

        assertThat(shell(0, "list", INSTALLATION)).contains("linked-project  [ACTIVE]", "accepted knowledge: 3",
                "https://example.test/linked.git", "other  [ARCHIVED]  no owner", "2 project(s).")
                .doesNotContain("secret");
        String plan = shell(0, "plan", INSTALLATION, "DELETE", "linked-project", "-");
        assertThat(plan).contains("  insights: 1", "accepted-knowledge=3", "changes=true");
        String digest = plan.substring(plan.indexOf("digest=") + 7).strip();

        assertThat(shell(1, "apply", INSTALLATION, "DELETE", "linked-project", "-", digest))
                .contains("Nothing was changed", "3 accepted knowledge");
        assertThat(shell(0, "apply", INSTALLATION, "DELETE", "linked-project", "-", digest,
                "--accepted-knowledge-confirmed")).contains("DELETE done");
        assertThat(shell(1, "apply", INSTALLATION, "DELETE", "linked-project", "-", digest,
                "--accepted-knowledge-confirmed")).contains("no project has this slug");
        assertThat(shell(0, "plan", INSTALLATION, "ARCHIVE", "other", "-")).contains("changes=false");

        assertThat(shell(1, "list", "devlog-ffffffffffffffff")).contains("not the expected standalone installation");
        assertThat(shell(1, "plan", INSTALLATION, "RENAME", "other", "-")).contains("unknown operation");
        assertThat(shell(1, "plan", INSTALLATION, "FOLLOW_SOURCE", "other", "x")).contains("not a UUID");
        assertThat(shell(1, "apply", INSTALLATION, "DELETE", "other", "-", digest, "--force"))
                .contains("unknown option");
    }

    private String shell(int expected, String... arguments) {
        String[] args = new String[arguments.length + 1];
        args[0] = ProjectAdministrationCommand.NAME;
        System.arraycopy(arguments, 0, args, 1, arguments.length);
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        PrintStream stream = new PrintStream(output, true, StandardCharsets.UTF_8);
        int code = ProjectAdministrationCommand.invoke(args, Map.of(
                "DEVLOG_STANDALONE_INSTALLATION_ID", INSTALLATION, "DB_URL", POSTGRES.getJdbcUrl(),
                "DB_USERNAME", POSTGRES.getUsername(), "DB_PASSWORD", POSTGRES.getPassword(),
                "COLLECTION_WORKSPACE_ROOT", workspaces.toString()), stream, stream);
        String text = output.toString(StandardCharsets.UTF_8);
        assertThat(code).as(text).isEqualTo(expected);
        return text;
    }

    private void assertFollowed(boolean followed) {
        assertThat(sources.findFollowedByType(SourceType.GIT_REPOSITORY).stream().map(Source::getId))
                .isEqualTo(followed ? List.of(LINKED_SOURCE) : List.of());
        assertThat(generations.findDueRetries(Instant.now())).hasSize(followed ? 1 : 0);
        assertThat(administration.list(null)).singleElement().satisfies(project ->
                assertThat(project.repositories().getFirst().followed()).isEqualTo(followed));
    }

    private ProjectOperationResult client(ProjectOperation operation, String slug, UUID source) {
        return client(operation, slug, source, administration.plan(operation, slug, source).digest());
    }

    private ProjectOperationResult client(ProjectOperation operation, String slug, UUID source, String digest) {
        return administration.apply(operation, slug, source, digest, false, CLIENT_CONFIRMED, "agent");
    }

    private void insertEveryLinkedRow() {
        transactions.executeWithoutResult(status -> {
            try {
                db.execute(new ClassPathResource("project-administration/rows-in-every-linked-table.sql")
                        .getContentAsString(StandardCharsets.UTF_8));
            } catch (java.io.IOException exception) {
                throw new java.io.UncheckedIOException(exception);
            }
        });
    }

    /** The number of rows of every table reachable from projects through foreign keys, as the schema is today. */
    private Map<String, Long> linkedRows() {
        Map<String, Long> rows = new TreeMap<>();
        for (String table : db.queryForList("""
                WITH RECURSIVE linked(id) AS (
                    SELECT 'projects'::regclass::oid
                    UNION
                    SELECT c.conrelid FROM pg_constraint c JOIN linked ON linked.id = c.confrelid
                     WHERE c.contype = 'f'
                ) SELECT id::regclass::text FROM linked
                """, String.class)) {
            rows.put(table, db.queryForObject("SELECT count(*) FROM " + table, Long.class));
        }
        return rows;
    }

    private long records() {
        return db.queryForObject("SELECT count(*) FROM project_administration_operations", Long.class);
    }

    private UUID project(String slug, String status) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, ?, ?, ?, now(), now())", id, slug, slug, status);
        return id;
    }

    private UUID source(UUID project) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at) "
                + "VALUES (?, ?, 'GIT_REPOSITORY', 'main', 'https://example.test/r.git', true, now(), now())",
                id, project);
        return id;
    }
}
