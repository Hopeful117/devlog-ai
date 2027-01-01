package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.collection.workspace.GitCommandException;
import com.hopeful117.devlogai.collection.workspace.GitCommandExecutor;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.source.entity.Source;
import com.hopeful117.devlogai.source.entity.SourceType;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import java.util.stream.IntStream;

import static com.hopeful117.devlogai.projectadministration.AdministrationChannel.CLIENT_CONFIRMED;
import static com.hopeful117.devlogai.projectadministration.AdministrationChannel.SHELL;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

@SpringBootTest(properties = {
        "devlog.security.mcp.agent-principal-id=agent",
        "devlog.security.mcp.agent-projects=listed",
        "devlog.security.mcp.client-decision-projects=decided",
        "devlog.security.mcp.project-administration-enabled=true",
        "devlog.repository-observation.enabled=true",
        "devlog.repository-observation.initial-delay=1h"
})
@Testcontainers
class ProjectCreationPostgresIntegrationTest {
    private static final AuthenticatedPrincipal AGENT =
            new AuthenticatedPrincipal("agent", PrincipalKind.AI_AGENT, "issuer");
    private static final AuthenticatedPrincipal LUDO =
            new AuthenticatedPrincipal("human", PrincipalKind.HUMAN, "issuer");
    private static final String HEAD = "a".repeat(40);
    private static final String URL = "https://github.com/me/tool";
    private static final List<String> WRITTEN = List.of("projects", "sources", "project_memberships",
            "project_agent_access", "project_ownership_grants", "project_ownership_grant_changes",
            "project_administration_operations");

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @MockitoBean
    private GitCommandExecutor git;
    @Autowired
    private JdbcTemplate db;
    @Autowired
    private ProjectCreationService creation;
    @Autowired
    private ProjectAdministrationService administration;
    @Autowired
    private CoreProjectAuthorizationService authorization;
    @Autowired
    private ProjectRepository projects;
    @Autowired
    private ProjectService projectService;
    @Autowired
    private SourceRepository sources;

    @BeforeEach
    void oneOwnedProject() {
        db.execute("TRUNCATE projects, project_administration_operations, project_ownership_grants CASCADE");
        owned("mine", "human");
        remote("ref: refs/heads/trunk\tHEAD\n" + HEAD + "\tHEAD");
    }

    @Test
    void createsEverythingShownAndOpensItWithoutARestart() {
        ProjectCreationPlan plan = creation.plan(request("My  Tool\n", URL + "/", null), false);
        assertThat(plan).extracting(ProjectCreationPlan::name, ProjectCreationPlan::slug,
                        ProjectCreationPlan::repositoryUrl, ProjectCreationPlan::branch, ProjectCreationPlan::revision,
                        ProjectCreationPlan::ownerProjects, ProjectCreationPlan::followed,
                        ProjectCreationPlan::adrExtractsSent, ProjectCreationPlan::decisionsOpen)
                .containsExactly("My Tool", "my-tool", URL, "trunk", HEAD, List.of("mine"), true, false, false);
        assertThat(count("projects")).isEqualTo(1);

        ProjectCreationResult result = creation.apply(request("My Tool", URL, "trunk"), false, plan.digest(),
                CLIENT_CONFIRMED, "agent");

        assertThat(projectService.getAll(LUDO)).anySatisfy(project ->
                assertThat(project.getSlug()).isEqualTo("my-tool"));
        assertThat(authorization.isConfiguredAgentFor(AGENT, result.projectId())).isTrue();
        assertThat(authorization.isAuthorized(AGENT, result.projectId(), "x")).isTrue();
        assertThat(authorization.canSubmitClientConfirmedDecisions(AGENT,
                projects.findById(result.projectId()).orElseThrow())).isFalse();
        assertThat(authorization.isConfiguredAgentFor(AGENT, projects.findBySlug("mine").orElseThrow().getId()))
                .as("existing projects stay closed").isFalse();
        assertThat(sources.findFollowedByType(SourceType.GIT_REPOSITORY)).singleElement().satisfies(source -> {
            assertThat(source).extracting(Source::getId, Source::getName, Source::getRepositoryUrl,
                    Source::getDefaultBranch).containsExactly(result.sourceId(), "tool", URL, "trunk");
            assertThat(source.getProvider()).hasToString("GITHUB");
        });
        assertThat(db.queryForMap("SELECT * FROM project_ownership_grants")).containsEntry("grant_kind", "CREATION")
                .containsEntry("actor_kind", "CLIENT_CONFIRMED").containsEntry("actor_principal_id", "agent")
                .containsEntry("destination_principal_id", "human");
        assertThat(db.queryForMap("SELECT * FROM project_administration_operations"))
                .containsEntry("operation", "CREATE").containsEntry("operation_id", result.operationId())
                .containsEntry("channel", "CLIENT_CONFIRMED").containsEntry("source_id", result.sourceId());
    }

    @Test
    void aRepeatedCallCreatesNothingAndSaysWhy() {
        String digest = creation.plan(request("Tool", URL, null), false).digest();
        create("Tool", URL, digest);
        Map<String, Long> before = rows();

        assertThatThrownBy(() -> create("Tool", URL, digest)).hasMessageContaining("already exists");
        assertThatThrownBy(() -> creation.plan(request("TOOL!", URL, null), false))
                .hasMessageContaining("already exists");
        for (String same : List.of(URL, URL + ".git", "https://GitHub.com/Me/Tool/")) {
            assertThatThrownBy(() -> creation.plan(request("Other", same, null), false))
                    .hasMessageContaining("already belongs to the project \"tool\"");
        }
        assertThat(rows()).isEqualTo(before);
    }

    @Test
    void simultaneousConfirmationsCreateOneProject() throws Exception {
        String digest = creation.plan(request("Tool", URL, null), false).digest();
        List<Callable<Boolean>> calls = IntStream.range(0, 6).mapToObj(index -> (Callable<Boolean>) () -> {
            try {
                create("Tool", URL, digest);
                return true;
            } catch (ProjectAdministrationRefusedException exception) {
                return false;
            }
        }).toList();
        try (var executor = Executors.newFixedThreadPool(6)) {
            long created = 0;
            for (var call : executor.invokeAll(calls)) {
                created += call.get() ? 1 : 0;
            }
            assertThat(created).isEqualTo(1);
        }
        assertThat(count("projects")).isEqualTo(2);
    }

    @Test
    void aFailureHalfwayLeavesNothing() {
        String digest = creation.plan(request("Tool", URL, null), false).digest();
        Map<String, Long> before = rows();
        db.execute("ALTER TABLE project_administration_operations ADD CONSTRAINT blocked CHECK (operation <> 'CREATE')");
        try {
            assertThatThrownBy(() -> create("Tool", URL, digest)).isInstanceOf(DataAccessException.class);
        } finally {
            db.execute("ALTER TABLE project_administration_operations DROP CONSTRAINT blocked");
        }
        assertThat(rows()).isEqualTo(before);
    }

    @Test
    void onlyTheSingleKnownOwnerCanReceiveTheProject() {
        String digest = creation.plan(request("Tool", URL, null), false).digest();
        owned("theirs", "someone-else");
        assertThatThrownBy(() -> creation.plan(request("Tool", URL, null), false))
                .hasMessageContaining("several people");
        assertThatThrownBy(() -> create("Tool", URL, digest)).hasMessageContaining("several people");
        db.execute("DELETE FROM project_memberships");
        assertThatThrownBy(() -> create("Tool", URL, digest)).hasMessageContaining("no project");
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "SELECT gen_random_uuid(), 'someone-else', id, 'PROJECT_OWNER' FROM projects WHERE slug = 'mine'");
        assertThatThrownBy(() -> create("Tool", URL, digest)).as("the owner changed since it was shown")
                .hasMessageContaining("changed since");
        assertThat(count("projects")).isEqualTo(2);
    }

    @Test
    void nothingOtherThanWhatWasShownIsCreated() {
        String digest = creation.plan(request("Tool", URL, null), false).digest();
        for (ProjectCreation other : List.of(request("Tool 2", URL, "trunk"), request("Tool", URL + "2", "trunk"),
                request("Tool", URL, "main"), new ProjectCreation("Tool", "text", URL, "trunk"))) {
            assertThatThrownBy(() -> creation.apply(other, false, digest, CLIENT_CONFIRMED, "agent"))
                    .hasMessageContaining("changed since");
        }
        assertThatThrownBy(() -> creation.apply(request("Tool", URL, null), false, digest, CLIENT_CONFIRMED, "agent"))
                .hasMessageContaining("branch");
        assertThatThrownBy(() -> create("Tool", URL, null)).hasMessageContaining("changed since");
        assertThat(count("projects")).isEqualTo(1);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "me/tool", "/tmp/repo", "file:///tmp/repo", "http://github.com/me/tool",
            "ssh://git@github.com/me/tool", "git@github.com:me/tool", "ext::sh -c id", "--upload-pack=id",
            "https://user:secret@github.com/me/tool", "https://token@github.com/me/tool",
            "https://github.com:8443/me/tool", "https://github.com/me/tool?x=1", "https://github.com/me/tool#x",
            "https://github.com/me/-tool", "https://github.com/../tool", "https://github.com/me/%2e%2e",
            "https://github.com/me", "https://github.com/me/tool x", "https://github.com/me/tool\nhttps://x.test/a/b"})
    void refusesAnAddressBeforeGitRuns(String url) {
        for (boolean anyHost : new boolean[]{false, true}) {
            assertThatThrownBy(() -> creation.plan(request("Tool", url, null), anyHost))
                    .isInstanceOf(ProjectAdministrationRefusedException.class).hasMessageContaining("must look like")
                    .hasMessageNotContaining("secret");
        }
        verifyNoInteractions(git);
    }

    @Test
    void anotherHostIsForTheOperatorOnly() {
        for (String url : List.of("https://git.example.test/me/tool", "https://github.com.example.test/me/tool",
                "https://127.0.0.1/me/tool")) {
            assertThatThrownBy(() -> creation.plan(request("Tool", url, null), false))
                    .hasMessageContaining("compose.sh projects add");
        }
        verifyNoInteractions(git);
        assertThat(creation.plan(request("Tool", "https://git.example.test/me/tool", null), true).branch())
                .isEqualTo("trunk");
    }

    @Test
    void explainsWhatTheRemoteAnswered() {
        remote("");
        assertThatThrownBy(() -> creation.plan(request("Tool", URL, null), false)).hasMessageContaining("empty");
        assertThatThrownBy(() -> creation.plan(request("Tool", URL, "next"), false))
                .hasMessageContaining("no branch named \"next\"");
        for (String branch : List.of("-x", "a..b", "a b")) {
            assertThatThrownBy(() -> creation.plan(request("Tool", URL, branch), false))
                    .hasMessageContaining("branch name");
        }
        remote(HEAD + "\trefs/heads/next");
        assertThat(creation.plan(request("Tool", URL, "next"), false).revision()).isEqualTo(HEAD);
        when(git.execute(any(), anyList())).thenThrow(new GitCommandException("fatal: internal detail", 128));
        assertThatThrownBy(() -> creation.plan(request("Tool", URL, null), false))
                .hasMessageContaining("Private repositories are not supported").hasMessageNotContaining("internal");
    }

    @Test
    void deletingAProjectRemovesItsAccessAndTheOperatorCanWithdrawIt() {
        create("Tool", URL, creation.plan(request("Tool", URL, null), false).digest());
        UUID first = projects.findBySlug("tool").orElseThrow().getId();
        operator(ProjectOperation.CLOSE_TO_AGENT, "tool");
        assertThat(authorization.isConfiguredAgentFor(AGENT, first)).isFalse();
        assertThat(administration.plan(ProjectOperation.CLOSE_TO_AGENT, "tool", null).changes()).isFalse();
        operator(ProjectOperation.OPEN_TO_AGENT, "tool");
        assertThat(authorization.isConfiguredAgentFor(AGENT, first)).isTrue();
        assertThat(authorization.agentProjectSlugs()).containsExactlyInAnyOrder("listed", "tool");

        operator(ProjectOperation.DELETE, "tool");
        assertThat(count("project_agent_access")).isZero();
        UUID reused = owned("tool", "human");
        assertThat(authorization.isConfiguredAgentFor(AGENT, reused)).isFalse();
    }

    /** Story 0329 D2: roots given when the project is added. */
    @Test
    void storesOnlyTheRootsThatDifferFromTheDefaultOnes() {
        var request = new ProjectCreation("Tool", null, URL, "trunk", "docs/architecture/adr/", "docs/stories");
        remote(HEAD + "\trefs/heads/trunk");
        ProjectCreationPlan plan = creation.plan(request, false);

        assertThat(plan.adrRoot()).isEqualTo("docs/architecture/adr");
        assertThat(plan.storyRoot()).isNull();
        assertThat(plan.adrExtractsSent()).as("a chosen ADR root waits for an explicit start").isFalse();

        creation.apply(request, false, plan.digest(), CLIENT_CONFIRMED, "agent");

        assertThat(db.queryForMap("SELECT adr_root, story_root FROM sources"))
                .containsEntry("adr_root", "docs/architecture/adr").containsEntry("story_root", null);
        assertThatThrownBy(() -> creation.plan(
                new ProjectCreation("Other", null, URL, null, "../adr", null), false))
                .isInstanceOf(ProjectAdministrationRefusedException.class);
    }

    @Test
    void saysWhenASettingAlreadyOpensDecisions() {
        assertThat(creation.plan(request("Decided", URL, null), false).decisionsOpen()).isTrue();
    }

    private ProjectCreationResult create(String name, String url, String digest) {
        return creation.apply(request(name, url, "trunk"), false, digest, CLIENT_CONFIRMED, "agent");
    }

    private void operator(ProjectOperation operation, String slug) {
        administration.apply(operation, slug, null, administration.plan(operation, slug, null).digest(), false,
                SHELL, "operator");
    }

    private void remote(String answer) {
        when(git.execute(any(), anyList())).thenReturn(answer);
    }

    private static ProjectCreation request(String name, String url, String branch) {
        return new ProjectCreation(name, null, url, branch);
    }

    private UUID owned(String slug, String principal) {
        UUID id = UUID.randomUUID();
        db.update("INSERT INTO projects (id, name, slug, status, created_at, updated_at) "
                + "VALUES (?, ?, ?, 'ACTIVE', now(), now())", id, slug, slug);
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, ?, ?, 'PROJECT_OWNER')", UUID.randomUUID(), principal, id);
        return id;
    }

    private Map<String, Long> rows() {
        return WRITTEN.stream().collect(java.util.stream.Collectors.toMap(table -> table, this::count));
    }

    private long count(String table) {
        return db.queryForObject("SELECT count(*) FROM " + table, Long.class);
    }
}
