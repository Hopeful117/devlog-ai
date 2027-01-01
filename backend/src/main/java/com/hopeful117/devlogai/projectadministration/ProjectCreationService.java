package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.ProjectOwnershipGrantRecorder;
import com.hopeful117.devlogai.collection.workspace.GitCommandException;
import com.hopeful117.devlogai.collection.workspace.GitCommandExecutor;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.shared.service.SlugServiceImpl;
import com.hopeful117.devlogai.source.entity.GitProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Creates a project with its owner, repository and agent access in one transaction (ADR-096), for the MCP client and
 * the shell. The web interface keeps its own path, where a signed-in human creates a project for themselves.
 */
@Service
public class ProjectCreationService {
    /** No user name, password, port, query, fragment or percent-encoding; no segment starting with a dash, no ".." segment. */
    private static final Pattern ADDRESS = Pattern.compile(
            "https://([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)((?:/\\.?[A-Za-z0-9_][A-Za-z0-9._-]*){2,})/?");
    private static final List<String> PUBLIC_HOSTS = List.of("github.com", "gitlab.com", "bitbucket.org");
    private static final Pattern BRANCH = Pattern.compile("[A-Za-z0-9_][A-Za-z0-9._/+#@-]*");
    private static final Pattern DEFAULT_BRANCH = Pattern.compile("ref: refs/heads/(\\S+)\\s+HEAD");
    private static final Pattern REVISION = Pattern.compile("([0-9a-f]{40}|[0-9a-f]{64})\\s+(\\S+)");

    private final JdbcTemplate db;
    private final GitCommandExecutor git;
    private final Path workspaceRoot;
    private final boolean followUp;
    private final boolean adrIndexing;
    private final List<String> decisionSlugs;

    @Autowired
    public ProjectCreationService(
            JdbcTemplate db, GitCommandExecutor git, @Value("${collection.workspace-root}") String workspaceRoot,
            @Value("${devlog.repository-observation.enabled:false}") boolean followUp,
            @Value("${devlog.retrieval.adr-indexing.enabled:false}") boolean adrIndexing,
            @Value("${devlog.security.mcp.client-decision-projects:}") String clientDecisionProjects) {
        this.db = db;
        this.git = git;
        this.workspaceRoot = Path.of(workspaceRoot).toAbsolutePath().normalize();
        this.followUp = followUp;
        this.adrIndexing = adrIndexing;
        this.decisionSlugs = Arrays.stream(clientDecisionProjects.split(",")).map(String::strip).toList();
    }

    /**
     * Everything that can be refused is refused here. The remote is contacted last, outside any transaction.
     * {@code anyHost} is for the operator, who types the address; Claude is limited to the public hosts.
     */
    public ProjectCreationPlan plan(ProjectCreation request, boolean anyHost) {
        ProjectCreation creation = checked(request, anyHost);
        State state = state(creation);
        String[] remote = remoteHead(creation);
        return plan(creation, remote[0], remote[1], state);
    }

    /** Creates exactly what was shown: the branch and the digest come from the plan. The remote is not read again. */
    @Transactional
    public ProjectCreationResult apply(ProjectCreation request, boolean anyHost, String digest,
                                       AdministrationChannel channel, String principalId) {
        ProjectCreation creation = checked(request, anyHost);
        if (creation.branch() == null) {
            throw refused("the branch shown to the user is missing.");
        }
        // Another creation, or a change of owner, waits here and is seen by the next one.
        db.execute("LOCK TABLE projects, sources, project_memberships IN SHARE ROW EXCLUSIVE MODE");
        State state = state(creation);
        ProjectCreationPlan plan = plan(creation, creation.branch(), null, state);
        if (!plan.digest().equals(digest)) {
            throw refused("the installation changed since the project was shown. Ask again to see its current state.");
        }
        UUID project = UUID.randomUUID();
        UUID source = UUID.randomUUID();
        UUID operation = UUID.randomUUID();
        db.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """, project, plan.name(), plan.slug(), plan.description());
        db.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, default_branch, provider, active,
                                     created_at, updated_at, adr_root, story_root)
                VALUES (?, ?, 'GIT_REPOSITORY', ?, ?, ?, ?, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, ?, ?)
                """, source, project, repositoryName(plan.repositoryUrl()), plan.repositoryUrl(), plan.branch(),
                provider(plan.repositoryUrl()).name(), plan.adrRoot(), plan.storyRoot());
        UUID membership = UUID.randomUUID();
        db.update("INSERT INTO project_memberships (id, principal_id, project_id, role) "
                + "VALUES (?, ?, ?, 'PROJECT_OWNER')", membership, state.owner(), project);
        ProjectOwnershipGrantRecorder receipts = new ProjectOwnershipGrantRecorder(db);
        receipts.recordGrant(operation, "CREATION", state.owner(), principalId,
                channel == AdministrationChannel.SHELL ? "OPERATOR" : "CLIENT_CONFIRMED", null);
        receipts.recordChange(operation, project, membership, "INSERTED", null);
        db.update("INSERT INTO project_agent_access (project_id) VALUES (?)", project);
        db.update("""
                INSERT INTO project_administration_operations
                    (operation_id, operation, project_id, project_slug, source_id, channel, principal_id, inventory)
                VALUES (?, 'CREATE', ?, ?, ?, ?, ?, '{}'::jsonb)
                """, operation, project, plan.slug(), source, channel.name(), principalId);
        return new ProjectCreationResult(project, plan.slug(), source, operation, plan.followed());
    }

    private record State(String slug, String owner, List<String> ownerProjects) {
    }

    private static ProjectCreation checked(ProjectCreation request, boolean anyHost) {
        String name = singleLine(request.name());
        String description = singleLine(request.description());
        if (name.isEmpty() || name.length() > 100) {
            throw refused("the project needs a name of at most 100 characters.");
        }
        String url = request.repositoryUrl() == null ? "" : request.repositoryUrl().strip();
        Matcher address = ADDRESS.matcher(url);
        if (url.length() > 300 || !address.matches()) {
            throw refused("the repository address must look like https://github.com/owner/name, without user name, "
                    + "password, port or option.");
        }
        if (!anyHost && !PUBLIC_HOSTS.contains(address.group(1).toLowerCase(Locale.ROOT))) {
            throw refused("only repositories on github.com, gitlab.com and bitbucket.org can be added from Claude. "
                    + "For another host, use \"compose.sh projects add\".");
        }
        String branch = request.branch() == null || request.branch().isBlank() ? null : request.branch().strip();
        if (branch != null && (branch.length() > 160 || !BRANCH.matcher(branch).matches() || branch.contains(".."))) {
            throw refused("this branch name is not accepted.");
        }
        return new ProjectCreation(name, description.isEmpty() ? null : description,
                url.endsWith("/") ? url.substring(0, url.length() - 1) : url, branch,
                root(request.adrRoot(), DocumentCorpus.ADR),
                root(request.storyRoot(), DocumentCorpus.ENGINEERING_STORY));
    }

    /** Null for the default root, so that only a chosen one is stored. Symbolic links are refused when read. */
    private static String root(String requested, DocumentCorpus corpus) {
        if (requested == null || requested.isBlank()) {
            return null;
        }
        try {
            String root = DocumentRoots.normalize(requested);
            return root.equals(corpus.root()) ? null : root;
        } catch (IllegalArgumentException invalid) {
            throw refused(invalid.getMessage() + ".");
        }
    }

    private State state(ProjectCreation creation) {
        String slug = new SlugServiceImpl().generate(creation.name());
        if (!slug.matches("[a-z0-9][a-z0-9-]*")) {
            throw refused("the project name must start with a letter or a digit that can be used in its slug.");
        }
        if (!db.queryForList("SELECT 1 FROM projects WHERE slug = ? OR lower(name) = lower(?)",
                Integer.class, slug, creation.name()).isEmpty()) {
            throw refused("a project named \"" + creation.name() + "\", or with the slug \"" + slug
                    + "\", already exists. It may come from an earlier attempt: use list_projects or "
                    + "\"projects list\".");
        }
        String identity = identity(creation.repositoryUrl());
        db.query("SELECT p.slug, s.repository_url FROM sources s JOIN projects p ON p.id = s.project_id", row -> {
            if (identity.equals(identity(row.getString("repository_url")))) {
                throw refused("this repository already belongs to the project \"" + row.getString("slug") + "\".");
            }
        });
        // ADR-096 D2: nobody chooses the owner. It is the only person who already owns projects here.
        List<String> owners = db.queryForList(
                "SELECT DISTINCT principal_id FROM project_memberships WHERE role = 'PROJECT_OWNER'", String.class);
        if (owners.size() != 1) {
            throw refused((owners.isEmpty() ? "no project of this installation has an owner yet"
                    : "several people own projects on this installation")
                    + ", so DevLog cannot tell whose project it would be. Create it in the web interface.");
        }
        return new State(slug, owners.getFirst(), db.queryForList("""
                SELECT p.slug FROM projects p JOIN project_memberships m ON m.project_id = p.id
                 WHERE m.role = 'PROJECT_OWNER' ORDER BY p.slug LIMIT 5
                """, String.class));
    }

    private ProjectCreationPlan plan(ProjectCreation creation, String branch, String revision, State state) {
        boolean decisions = decisionSlugs.contains(state.slug());
        // Free texts are single lines, so a line break cannot be forged between two fields.
        String digest = ProjectAdministrationService.sha256(String.join("\n", "CREATE", creation.name(), state.slug(),
                String.valueOf(creation.description()), creation.repositoryUrl(), branch, state.owner(),
                followUp + "|" + adrIndexing + "|" + decisions,
                String.valueOf(creation.adrRoot()), String.valueOf(creation.storyRoot())));
        return new ProjectCreationPlan(creation.name(), state.slug(), creation.description(),
                creation.repositoryUrl(), branch, revision, state.ownerProjects(), followUp,
                // Story 0329 D5: nothing of a configured ADR root is sent before an explicit start.
                followUp && adrIndexing && creation.adrRoot() == null, decisions, digest,
                creation.adrRoot(), creation.storyRoot());
    }

    /** One read of the remote's references: no clone. Returns the branch and its revision. */
    private String[] remoteHead(ProjectCreation creation) {
        String wanted = creation.branch() == null ? "HEAD" : "refs/heads/" + creation.branch();
        String output;
        try {
            Files.createDirectories(workspaceRoot);
            output = git.execute(workspaceRoot, List.of("-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                    "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=20",
                    "ls-remote", "--symref", "--", creation.repositoryUrl(), wanted));
        } catch (GitCommandException | IOException exception) {
            throw refused("DevLog cannot read this repository. It may be private, misspelled or unreachable. "
                    + "Private repositories are not supported.");
        }
        String branch = creation.branch();
        String revision = null;
        for (String line : output.lines().map(String::strip).toList()) {
            Matcher symbolic = DEFAULT_BRANCH.matcher(line);
            Matcher reference = REVISION.matcher(line);
            if (branch == null && symbolic.matches()) {
                branch = symbolic.group(1);
            } else if (reference.matches() && reference.group(2).equals(wanted)) {
                revision = reference.group(1);
            }
        }
        if (branch == null || revision == null) {
            throw refused(creation.branch() == null ? "this repository is empty or has no default branch."
                    : "this repository has no branch named \"" + creation.branch() + "\".");
        }
        if (!BRANCH.matcher(branch).matches() || branch.contains("..") || branch.length() > 160) {
            throw refused("the name of this repository's default branch is not accepted.");
        }
        return new String[]{branch, revision};
    }

    /** The same repository written differently: scheme, credentials, case, ".git" and trailing slash are ignored. */
    static String identity(String url) {
        String value = url.strip().toLowerCase(Locale.ROOT).replaceFirst("^[a-z+]+://", "")
                .replaceFirst("^[^/@]*@", "").replaceFirst("^([^/:]+):(?!\\d+/)", "$1/");
        return value.replaceFirst("/+$", "").replaceFirst("\\.git$", "");
    }

    private static String repositoryName(String url) {
        return url.substring(url.lastIndexOf('/') + 1).replaceFirst("\\.git$", "");
    }

    private static GitProvider provider(String url) {
        Matcher address = ADDRESS.matcher(url);
        return switch (address.matches() ? address.group(1).toLowerCase(Locale.ROOT) : "") {
            case "github.com" -> GitProvider.GITHUB;
            case "gitlab.com" -> GitProvider.GITLAB;
            case "bitbucket.org" -> GitProvider.BITBUCKET;
            default -> GitProvider.GENERIC_GIT;
        };
    }

    private static String singleLine(String text) {
        return text == null ? "" : text.replaceAll("[\\p{C}\\p{Z}\\s]+", " ").strip();
    }

    private static ProjectAdministrationRefusedException refused(String reason) {
        return new ProjectAdministrationRefusedException(reason);
    }
}
