package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.client.DevlogAdminClient;
import hopefull117.devlogai_mcp.mcp_server.resource.ResourceSupport;
import hopefull117.devlogai_mcp.mcp_server.service.CoreCallPolicy;
import hopefull117.devlogai_mcp.mcp_server.service.McpAuthenticatedPrincipalProvider;
import io.modelcontextprotocol.spec.McpError;
import io.modelcontextprotocol.spec.McpSchema;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.mcp.annotation.McpTool;
import org.springframework.ai.mcp.annotation.McpToolParam;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.lang.Nullable;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.function.Supplier;

import static hopefull117.devlogai_mcp.mcp_server.tool.ConfirmationDialog.quote;
import static hopefull117.devlogai_mcp.mcp_server.tool.ConfirmationDialog.quoted;
import static hopefull117.devlogai_mcp.mcp_server.tool.ConfirmationDialog.singleLine;

/**
 * Lists, adds, follows, archives and deletes projects (ADR-095, ADR-096). As for proposals, the dialog text is built here from data
 * read from Core, and only an explicit confirmation leads to a change. A deletion also needs the slug to be typed.
 */
@Component
@RequiredArgsConstructor
public class ProjectAdministrationTool {
    private static final String CONFIRM = "confirm";
    private static final String SLUG = "slug";
    private static final String SET_DOCUMENT_ROOTS = "SET_DOCUMENT_ROOTS";
    private static final Logger log = LoggerFactory.getLogger(ProjectAdministrationTool.class);

    private final DevlogAdminClient adminClient;
    private final ResourceSupport support;
    private final ObjectMapper objectMapper;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    @McpTool(
            name = "list_projects",
            annotations = @McpTool.McpAnnotations(
                    readOnlyHint = true, destructiveHint = false, idempotentHint = true, openWorldHint = false),
            description = "Lists the DevLog projects: slug, status, whether they have an owner, how much accepted "
                    + "knowledge they hold, and their repositories with their id and whether each is followed "
                    + "(when the installation's automatic follow-up is on). "
                    + "Read-only. Without the installation's project administration setting, only the projects already "
                    + "open to this client are listed."
    )
    public String listProjects(McpSyncRequestContext requestContext) {
        try {
            JsonNode projects = objectMapper.readTree(adminClient.listAdministeredProjects(bearerToken(requestContext)));
            return objectMapper.writeValueAsString(Map.of("projects", projects));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.map(
                    exception, "Projects not found", false, "listing the projects"));
        }
    }

    @McpTool(
            name = "register_project",
            description = "Adds a project with its public Git repository, after the user confirms it in a dialog that "
                    + "DevLog opens in the client. The project belongs to the installation's owner and becomes "
                    + "readable by this client at once. Only https addresses on github.com, gitlab.com and "
                    + "bitbucket.org are accepted. "
                    + "Call it only when the user asked for it, and not again after a refusal unless they ask."
    )
    public String registerProject(
            @McpToolParam(description = "Name of the project, at most 100 characters", required = true)
            String name,
            @McpToolParam(description = "Address of the repository, e.g. https://github.com/owner/repo", required = true)
            String repositoryUrl,
            @McpToolParam(description = "One-line description, at most 160 characters", required = false)
            @Nullable String description,
            @McpToolParam(description = "Branch to follow; the repository's default branch when absent", required = false)
            @Nullable String defaultBranch,
            @McpToolParam(description = "Directory of its ADRs when it is not docs/decisions", required = false)
            @Nullable String adrRoot,
            @McpToolParam(description = "Directory of its Engineering Stories when it is not docs/stories",
                    required = false)
            @Nullable String storyRoot,
            McpSyncRequestContext requestContext
    ) {
        if (name == null || name.isBlank() || repositoryUrl == null || repositoryUrl.isBlank()) {
            throw ResourceSupport.invalidParams("name and repositoryUrl are required");
        }
        if (!ConfirmationDialog.available(requestContext)) {
            return dialogUnavailable();
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("name", name);
        body.put("repositoryUrl", repositoryUrl);
        body.put("description", description);
        body.put("branch", defaultBranch);
        body.put("adrRoot", adrRoot);
        body.put("storyRoot", storyRoot);
        body.put("clientConfirmed", false);
        JsonNode plan;
        try {
            plan = objectMapper.readTree(adminClient.previewProjectCreation(bearerToken(requestContext), body));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.map(
                    exception, "Project not found", false, "preparing the confirmation"));
        }
        for (String field : List.of("name", "slug", "repositoryUrl", "branch", "revision", "digest")) {
            if (plan.path(field).asText("").isBlank()) {
                throw CoreCallPolicy.coreConflict("DevLog did not return the project to confirm. Nothing was changed.");
            }
        }
        String refusal = ask(creationDialog(plan), boxForm("I confirm this addition",
                        "The project can be deleted later. What was sent to the embedding provider cannot be recalled."),
                answer -> Boolean.TRUE.equals(answer.get(CONFIRM)) ? null : boxNotTicked(), requestContext);
        if (refusal != null) {
            return refusal;
        }
        // Submit what was shown, not what was asked: Core normalised it.
        for (String field : List.of("name", "repositoryUrl", "branch", "digest")) {
            body.put(field, plan.path(field).asText());
        }
        body.put("description", plan.path("description").isTextual() ? plan.path("description").asText() : null);
        body.put("adrRoot", text(plan, "adrRoot"));
        body.put("storyRoot", text(plan, "storyRoot"));
        body.put("clientConfirmed", true);
        try {
            JsonNode result = objectMapper.readTree(
                    adminClient.createConfirmedProject(bearerToken(requestContext), body));
            return objectMapper.writeValueAsString(Map.of("status", "DONE", "result", result, "next",
                    result.path("followed").asBoolean()
                            ? "The first import starts by itself within about five minutes."
                            : "The automatic follow-up is off: use sync_project_history to import the repository."));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.mapMutation(
                    exception, "Project not found", "project creation",
                    "Use list_projects: the project is there or nothing was created."));
        }
    }

    @McpTool(
            name = "set_project_source_active",
            description = "Follows, or stops following, one repository of a project, after the user confirms it in a "
                    + "dialog that DevLog opens in the client. Nothing is lost and it can be reversed. "
                    + "Call it only when the user asked for it, and not again after a refusal unless they ask."
    )
    public String setProjectSourceActive(
            @McpToolParam(description = "Slug of the project (from list_projects)", required = true)
            String projectSlug,
            @McpToolParam(description = "UUID of the repository (from list_projects)", required = true)
            String sourceId,
            @McpToolParam(description = "true to follow the repository, false to stop following it", required = true)
            boolean active,
            McpSyncRequestContext requestContext
    ) {
        Map<String, Object> request = request(active ? "FOLLOW_SOURCE" : "UNFOLLOW_SOURCE", projectSlug);
        request.put("sourceId", support.requireUuid(sourceId, "sourceId").toString());
        return confirmed(request, requestContext);
    }

    @McpTool(
            name = "set_source_document_roots",
            description = "Sets where one repository of a project keeps its ADRs and Engineering Stories, after the "
                    + "user confirms it in a dialog that DevLog opens in the client. The defaults are docs/decisions "
                    + "and docs/stories; give them to go back. Nothing is sent to the embedding provider: a semantic "
                    + "index of a new root starts only with start_adr_indexing or start_story_indexing. "
                    + "Call it only when the user asked for it, and not again after a refusal unless they ask."
    )
    public String setSourceDocumentRoots(
            @McpToolParam(description = "Slug of the project (from list_projects)", required = true)
            String projectSlug,
            @McpToolParam(description = "UUID of the repository (from list_projects)", required = true)
            String sourceId,
            @McpToolParam(description = "Directory of the ADRs, relative to the repository root, e.g. "
                    + "docs/architecture/adr; unchanged when absent", required = false)
            @Nullable String adrRoot,
            @McpToolParam(description = "Directory of the Engineering Stories, e.g. docs/architecture/stories; "
                    + "unchanged when absent", required = false)
            @Nullable String storyRoot,
            McpSyncRequestContext requestContext
    ) {
        if ((adrRoot == null || adrRoot.isBlank()) && (storyRoot == null || storyRoot.isBlank())) {
            throw ResourceSupport.invalidParams("adrRoot or storyRoot is required");
        }
        Map<String, Object> request = request(SET_DOCUMENT_ROOTS, projectSlug);
        request.put("sourceId", support.requireUuid(sourceId, "sourceId").toString());
        request.put("adrRoot", adrRoot == null || adrRoot.isBlank() ? null : adrRoot);
        request.put("storyRoot", storyRoot == null || storyRoot.isBlank() ? null : storyRoot);
        return confirmed(request, requestContext);
    }

    @McpTool(
            name = "archive_project",
            description = "Archives a project, or reactivates an archived one, after the user confirms it in a dialog "
                    + "that DevLog opens in the client. An archived project keeps all its content but its "
                    + "repositories are no longer followed. It can be reversed. "
                    + "Call it only when the user asked for it, and not again after a refusal unless they ask."
    )
    public String archiveProject(
            @McpToolParam(description = "Slug of the project (from list_projects)", required = true)
            String projectSlug,
            @McpToolParam(description = "true to archive the project, false to reactivate it", required = true)
            boolean archived,
            McpSyncRequestContext requestContext
    ) {
        return confirmed(request(archived ? "ARCHIVE" : "REACTIVATE", projectSlug), requestContext);
    }

    @McpTool(
            name = "delete_project",
            description = "Permanently deletes a project and everything DevLog stored about it, after the user types "
                    + "its slug in a dialog that DevLog opens in the client. It cannot be undone; the Git repository "
                    + "itself is not touched. A project holding accepted knowledge is refused: archive it instead. "
                    + "Call it only when the user asked for the deletion, and not again after a refusal unless they ask."
    )
    public String deleteProject(
            @McpToolParam(description = "Slug of the project (from list_projects)", required = true)
            String projectSlug,
            McpSyncRequestContext requestContext
    ) {
        return confirmed(request("DELETE", projectSlug), requestContext);
    }

    private static Map<String, Object> request(String operation, String projectSlug) {
        if (projectSlug == null || projectSlug.isBlank()) {
            throw ResourceSupport.invalidParams("projectSlug is required");
        }
        Map<String, Object> request = new LinkedHashMap<>();
        request.put("operation", operation);
        request.put("projectSlug", projectSlug.strip());
        return request;
    }

    private String confirmed(Map<String, Object> request, McpSyncRequestContext context) {
        if (!ConfirmationDialog.available(context)) {
            return dialogUnavailable();
        }
        JsonNode plan = preview(request, context);
        if (!plan.path("changes").asBoolean()) {
            return unchanged("ALREADY_DONE", "The project is already in this state.");
        }
        boolean deletion = "DELETE".equals(request.get("operation"));
        String refusal = ask(dialog((String) request.get("operation"), plan),
                deletion ? slugForm() : boxForm("I confirm this change", "It can be reversed later."),
                answer -> {
                    if (!deletion) {
                        return Boolean.TRUE.equals(answer.get(CONFIRM)) ? null : boxNotTicked();
                    }
                    return answer.get(SLUG) instanceof String typed
                            && typed.strip().equals(plan.at("/project/slug").asText()) ? null
                            : unchanged("SLUG_MISMATCH", "The slug typed by the user is not the slug of the project.");
                }, context);
        if (refusal != null) {
            return refusal;
        }
        if (SET_DOCUMENT_ROOTS.equals(request.get("operation"))) {
            // Submit what was shown, not what was asked: Core normalised it.
            request.put("adrRoot", text(plan, "newAdrRoot"));
            request.put("storyRoot", text(plan, "newStoryRoot"));
        }
        request.put("digest", plan.path("digest").asText());
        return submit(request, context);
    }

    /** Null once the user has confirmed; otherwise the answer that says why nothing was changed. */
    @Nullable
    private String ask(String text, Map<String, Object> form, Function<Map<String, Object>, String> check,
                       McpSyncRequestContext context) {
        McpSchema.ElicitResult answer;
        try {
            answer = context.elicit(McpSchema.ElicitFormRequest.builder(text, form).build());
        } catch (RuntimeException failure) {
            // Timeout, disconnection or malformed answer: none of them is a confirmation.
            log.warn("Project confirmation ended without an answer: {}", failure.getClass().getSimpleName());
            return unchanged("NO_ANSWER", "No valid answer was received in time. An answer given later in that "
                    + "dialog is ignored.");
        }
        if (answer == null || answer.action() != McpSchema.ElicitResult.Action.ACCEPT) {
            return unchanged("REFUSED", "The user declined or closed the dialog.");
        }
        return check.apply(answer.content() == null ? Map.of() : answer.content());
    }

    private String boxNotTicked() {
        return unchanged("BOX_NOT_TICKED", "The user submitted the dialog without ticking the box.");
    }

    private String dialogUnavailable() {
        return unchanged("DIALOG_UNAVAILABLE", "This client cannot show the confirmation dialog. "
                + "On the installation's machine, use \"compose.sh projects\".");
    }

    private JsonNode preview(Map<String, Object> request, McpSyncRequestContext context) {
        JsonNode plan;
        try {
            Map<String, Object> body = new LinkedHashMap<>(request);
            body.put("clientConfirmed", false);
            plan = objectMapper.readTree(adminClient.previewProjectOperation(bearerToken(context), body));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.map(
                    exception, "Project not found", false, "preparing the confirmation"));
        }
        if (plan.path("digest").asText("").isBlank() || !request.get("operation").equals(plan.path("operation").asText())
                || !request.get("projectSlug").equals(plan.at("/project/slug").asText())) {
            throw CoreCallPolicy.coreConflict("DevLog did not return the operation to confirm. Nothing was changed.");
        }
        return plan;
    }

    private String submit(Map<String, Object> request, McpSyncRequestContext context) {
        try {
            Map<String, Object> body = new LinkedHashMap<>(request);
            body.put("clientConfirmed", true);
            JsonNode result = objectMapper.readTree(adminClient.submitProjectOperation(bearerToken(context), body));
            return objectMapper.writeValueAsString(Map.of("status", "DONE", "result", result));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.mapMutation(
                    exception, "Project not found", "project operation",
                    "Use list_projects: the operation is complete or absent."));
        }
    }

    private McpError refusal(Exception exception, Supplier<McpError> otherwise) {
        return ConfirmationDialog.refusal(objectMapper, exception,
                "PROJECT_ADMINISTRATION_FORBIDDEN", "PROJECT_ADMINISTRATION_REFUSED", otherwise);
    }

    /** Read again after the dialog, because the token may have been renewed while the user was reading. */
    private String bearerToken(McpSyncRequestContext context) {
        return principalProvider.currentPrincipal(context)
                .map(McpAuthenticatedPrincipalProvider.McpPrincipal::bearerToken)
                .filter(token -> !token.isBlank())
                .orElseThrow(() -> ResourceSupport.unauthenticated(
                        "Authentication is required to administer projects. Nothing was changed."));
    }

    private static String dialog(String operation, JsonNode plan) {
        JsonNode project = plan.path("project");
        StringBuilder text = new StringBuilder("DevLog — ").append(switch (operation) {
            case "FOLLOW_SOURCE" -> "FOLLOW a repository again";
            case "UNFOLLOW_SOURCE" -> "STOP FOLLOWING a repository";
            case "ARCHIVE" -> "ARCHIVE a project: its repositories are no longer followed, its content is kept";
            case "REACTIVATE" -> "REACTIVATE a project: its active repositories are followed again";
            case SET_DOCUMENT_ROOTS -> "CHANGE where a repository keeps its documents";
            default -> "DELETE a project PERMANENTLY";
        }).append("\nProject: ").append(quoted(project.path("name").asText("")))
                .append(" (").append(singleLine(project.path("slug").asText(""))).append(")\n");
        if (!project.path("hasOwner").asBoolean()) {
            text.append("This project has no owner.\n");
        }
        JsonNode only = plan.path("repository");
        for (JsonNode repository : project.path("repositories")) {
            if (!only.isObject() || only.path("id").equals(repository.path("id"))) {
                text.append("Repository: ").append(quoted(repository.path("url").asText(""))).append('\n');
            }
        }
        if (SET_DOCUMENT_ROOTS.equals(operation)) {
            appendRoot(text, "ADRs", only.path("adrRoot"), text(plan, "newAdrRoot"));
            appendRoot(text, "Engineering Stories", only.path("storyRoot"), text(plan, "newStoryRoot"));
            text.append("\nSearches by words use the new directory at once. Nothing is sent to the embedding "
                    + "provider until you ask to start an index.\n");
        }
        if ("DELETE".equals(operation)) {
            text.append("\nDevLog will lose:\n");
            for (Map.Entry<String, JsonNode> entry : plan.path("inventory").properties()) {
                if (entry.getValue().asLong() > 0) {
                    text.append("- ").append(singleLine(entry.getKey())).append(": ")
                            .append(entry.getValue().asLong()).append('\n');
                }
            }
            text.append("The Git repository itself is not deleted.\n");
        }
        return text.toString();
    }

    private static void appendRoot(StringBuilder text, String label, JsonNode current, @Nullable String changed) {
        text.append(label).append(": ").append(quoted(current.asText("")));
        if (changed != null) {
            text.append(" -> ").append(quote(singleLine(changed)));
        }
        text.append('\n');
    }

    @Nullable
    private static String text(JsonNode plan, String field) {
        return plan.path(field).isTextual() ? plan.path(field).asText() : null;
    }

    /** The address is shown whole: Core limits its length and characters. */
    private static String creationDialog(JsonNode plan) {
        StringBuilder text = new StringBuilder("DevLog — ADD a project\nProject: ")
                .append(quoted(plan.path("name").asText())).append(" (").append(singleLine(plan.path("slug").asText()))
                .append(")\n");
        if (plan.path("description").isTextual()) {
            text.append("Description: ").append(quoted(plan.path("description").asText())).append('\n');
        }
        text.append("Repository: ").append(quote(singleLine(plan.path("repositoryUrl").asText())))
                .append("\nBranch: ").append(quoted(plan.path("branch").asText())).append(", currently at ")
                .append(singleLine(plan.path("revision").asText()), 0, 12).append("\nOwner: the owner of ");
        List<String> owned = new ArrayList<>();
        plan.path("ownerProjects").forEach(slug -> owned.add(singleLine(slug.asText())));
        text.append(String.join(", ", owned)).append("\n\nClaude will be able to read this project.\n");
        if (plan.path("decisionsOpen").asBoolean()) {
            text.append("Claude will also be able to submit decisions that you confirm: this slug is in a setting.\n");
        }
        if (plan.path("adrRoot").isTextual()) {
            text.append("ADRs: ").append(quote(singleLine(plan.path("adrRoot").asText()))).append('\n');
        }
        if (plan.path("storyRoot").isTextual()) {
            text.append("Engineering Stories: ").append(quote(singleLine(plan.path("storyRoot").asText())))
                    .append('\n');
        }
        text.append(plan.path("followed").asBoolean() ? "The repository will be followed.\n"
                : "The automatic follow-up is off: nothing is imported by itself.\n");
        if (plan.path("adrExtractsSent").asBoolean()) {
            text.append("Extracts of its ADRs may be sent to the embedding provider.\n");
        }
        return text.toString();
    }

    private static Map<String, Object> boxForm(String title, String description) {
        return form(CONFIRM, Map.of("type", "boolean", "title", title,
                "description", description, "default", false));
    }

    private static Map<String, Object> slugForm() {
        return form(SLUG, Map.of("type", "string", "title", "Type the project's slug to delete it",
                "description", "This cannot be undone."));
    }

    private static Map<String, Object> form(String field, Map<String, Object> definition) {
        return Map.of("type", "object", "properties", Map.of(field, definition), "required", List.of(field));
    }

    private String unchanged(String reason, String explanation) {
        return objectMapper.writeValueAsString(Map.of("status", "UNCHANGED", "reason", reason,
                "message", "Nothing was changed. " + explanation));
    }
}
