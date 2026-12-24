package hopefull117.devlogai_mcp.mcp_server.tool;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.annotation.JsonPropertyDescription;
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
import org.springframework.web.client.RestClientResponseException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Submits proposal decisions after the user confirmed them in a dialog of the MCP client (ADR-094 D2, D3).
 *
 * <p>The dialog text is built here, from data read from Core. Only an accepted dialog whose box is ticked
 * leads to a submission; every other outcome records nothing.
 */
@Component
@RequiredArgsConstructor
public class DecideProposalsTool {
    static final int MAX_DECISIONS = 20;
    static final int MAX_COMMENT = 300;
    private static final int MAX_TITLE = 160;
    private static final String CONFIRM = "confirm";
    private static final String WEB = "The project owner can decide in the DevLog web interface.";
    private static final Logger log = LoggerFactory.getLogger(DecideProposalsTool.class);

    private final DevlogAdminClient adminClient;
    private final ResourceSupport support;
    private final ObjectMapper objectMapper;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    public enum Decision { ACCEPTED, REJECTED }

    public enum Severity { INFO, WARNING, CRITICAL }

    public record ProposalDecision(
            @JsonProperty(required = true)
            @JsonPropertyDescription("UUID of the proposal (from list_pending_proposals)")
            String proposalId,
            @JsonProperty(required = true)
            @JsonPropertyDescription("The decision the user asked for")
            Decision decision,
            @JsonProperty
            @JsonPropertyDescription("Optional reason, at most 300 characters. Shown to the user as written by you.")
            String comment,
            @JsonProperty
            @JsonPropertyDescription("Required when accepting an INSIGHT, forbidden otherwise. "
                    + "Shown to the user as chosen by you.")
            Severity insightSeverity) {
    }

    @McpTool(
            name = "decide_proposals",
            description = "Accepts or rejects up to 20 pending proposals of one project, after the user confirms them "
                    + "in a dialog that DevLog opens in the client. Call it only for decisions the user asked for. "
                    + "Nothing is recorded unless the user ticks the box and submits; the batch is recorded entirely "
                    + "or not at all. An accepted proposal becomes trusted project knowledge and no decision can be "
                    + "undone. Do not call it again after a refusal unless the user asks. The project must be enabled "
                    + "for client-confirmed decisions; otherwise the owner decides in the DevLog web interface."
    )
    public String decideProposals(
            @McpToolParam(description = "Slug identifying the DevLog project", required = true)
            String projectSlug,
            @McpToolParam(description = "The decisions to confirm, 1 to 20, each on a different proposal", required = true)
            List<ProposalDecision> decisions,
            McpSyncRequestContext requestContext
    ) {
        List<Map<String, Object>> batch = validated(decisions);
        if (!dialogAvailable(requestContext)) {
            return notRecorded("DIALOG_UNAVAILABLE", "This client cannot show the confirmation dialog. " + WEB);
        }
        UUID projectId = support.requireProjectId(projectSlug, requestContext);

        JsonNode preview = preview(projectId, batch, requestContext);
        String message = dialog(preview, batch);

        McpSchema.ElicitResult answer;
        try {
            answer = requestContext.elicit(McpSchema.ElicitFormRequest.builder(message, confirmationForm()).build());
        } catch (RuntimeException failure) {
            // Timeout, disconnection or malformed answer: none of them is a confirmation.
            log.warn("Proposal confirmation ended without an answer: {}", failure.getClass().getSimpleName());
            return notRecorded("NO_ANSWER", "No valid answer was received in time. An answer given later in that "
                    + "dialog is ignored.");
        }
        if (answer == null || answer.action() != McpSchema.ElicitResult.Action.ACCEPT) {
            return notRecorded("REFUSED", "The user declined or closed the dialog.");
        }
        if (answer.content() == null || !Boolean.TRUE.equals(answer.content().get(CONFIRM))) {
            return notRecorded("BOX_NOT_TICKED", "The user submitted the dialog without ticking the box.");
        }
        return submit(projectId, batch, requestContext);
    }

    private List<Map<String, Object>> validated(List<ProposalDecision> decisions) {
        if (decisions == null || decisions.isEmpty() || decisions.size() > MAX_DECISIONS) {
            throw ResourceSupport.invalidParams("decisions must contain 1 to " + MAX_DECISIONS
                    + " items, so that the user can read them all. Split a larger request.");
        }
        List<Map<String, Object>> batch = new ArrayList<>();
        for (ProposalDecision item : decisions) {
            if (item == null || item.decision() == null) {
                throw ResourceSupport.invalidParams("each item needs a proposalId and a decision");
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("proposalId", support.requireUuid(item.proposalId(), "proposalId").toString());
            body.put("decision", item.decision().name());
            // The cleaned comment is both shown and recorded, so the user confirms exactly what is stored.
            String comment = singleLine(item.comment());
            if (comment.length() > MAX_COMMENT) {
                throw ResourceSupport.invalidParams("a comment is limited to " + MAX_COMMENT + " characters");
            }
            if (!comment.isEmpty()) body.put("comment", comment);
            if (item.insightSeverity() != null) body.put("insightSeverity", item.insightSeverity().name());
            batch.add(body);
        }
        return batch;
    }

    private static boolean dialogAvailable(@Nullable McpSyncRequestContext context) {
        if (context == null || !context.elicitEnabled()) return false;
        var elicitation = context.clientCapabilities().elicitation();
        // An empty capability means form support; a client may also declare URL support only.
        return elicitation.form() != null || elicitation.url() == null;
    }

    private JsonNode preview(UUID projectId, List<Map<String, Object>> batch, McpSyncRequestContext context) {
        JsonNode preview;
        try {
            preview = objectMapper.readTree(adminClient.previewClientConfirmedDecisions(
                    bearerToken(context), projectId, Map.of("clientConfirmed", false, "decisions", batch)));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.map(
                    exception, "Project not found", false, "preparing the confirmation"));
        }
        JsonNode proposals = preview.path("proposals");
        boolean complete = proposals.size() == batch.size();
        for (int i = 0; complete && i < batch.size(); i++) {
            String digest = proposals.path(i).path("contentDigest").asText("");
            complete = !digest.isBlank()
                    && batch.get(i).get("proposalId").equals(proposals.path(i).path("proposalId").asText(""));
            batch.get(i).put("contentDigest", digest);
        }
        if (!complete) {
            throw CoreCallPolicy.coreConflict("DevLog did not return the content to confirm. No decision was recorded.");
        }
        return preview;
    }

    private String submit(UUID projectId, List<Map<String, Object>> batch, McpSyncRequestContext context) {
        try {
            JsonNode recorded = objectMapper.readTree(adminClient.submitClientConfirmedDecisions(
                    bearerToken(context), projectId, Map.of("clientConfirmed", true, "decisions", batch)));
            return objectMapper.writeValueAsString(Map.of(
                    "status", "RECORDED", "decisions", recorded.path("decisions")));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.mapMutation(
                    exception, "Project not found", "recording of the decisions",
                    "Use list_pending_proposals: the batch is recorded entirely or not at all."));
        }
    }

    /** Core's own refusals name the proposal and the reason; other failures keep the shared mapping. */
    private McpError refusal(Exception exception, java.util.function.Supplier<McpError> otherwise) {
        if (exception instanceof McpError error) return error;
        if (exception instanceof RestClientResponseException response) {
            try {
                JsonNode body = objectMapper.readTree(response.getResponseBodyAsString());
                switch (body.path("code").asText("")) {
                    case "PROPOSAL_DECISION_FORBIDDEN":
                        return CoreCallPolicy.coreAuthorizationFailed(body.path("message").asText());
                    case "PROPOSAL_BATCH_REFUSED":
                        return CoreCallPolicy.coreConflict(body.path("message").asText());
                    default:
                }
            } catch (RuntimeException notJson) {
                // A proxy answer: use the shared mapping.
            }
        }
        return otherwise.get();
    }

    /** Read again after the dialog, because the token may have been renewed while the user was reading. */
    private String bearerToken(McpSyncRequestContext context) {
        return principalProvider.currentPrincipal(context)
                .map(McpAuthenticatedPrincipalProvider.McpPrincipal::bearerToken)
                .filter(token -> !token.isBlank())
                .orElseThrow(() -> ResourceSupport.unauthenticated(
                        "Authentication is required to decide on proposals. No decision was recorded."));
    }

    private static Map<String, Object> confirmationForm() {
        return Map.of(
                "type", "object",
                "properties", Map.of(CONFIRM, Map.of(
                        "type", "boolean",
                        "title", "I confirm these decisions",
                        "description", "They cannot be undone.",
                        "default", false)),
                "required", List.of(CONFIRM));
    }

    private static String dialog(JsonNode preview, List<Map<String, Object>> batch) {
        long accepted = batch.stream().filter(item -> "ACCEPTED".equals(item.get("decision"))).count();
        StringBuilder text = new StringBuilder("DevLog — project ")
                .append(quoted(preview.path("projectName").asText("")))
                .append(" (").append(singleLine(preview.path("projectSlug").asText(""))).append(")\n")
                .append("To accept: ").append(accepted)
                .append(accepted > 0 ? " (each creates trusted project knowledge)" : "")
                .append(". To reject: ").append(batch.size() - accepted).append(".\n")
                .append("Titles were written by AI.\n");
        for (int i = 0; i < batch.size(); i++) {
            Map<String, Object> item = batch.get(i);
            JsonNode shown = preview.path("proposals").path(i);
            String title = shown.path("title").asText("");
            text.append('\n').append(i + 1).append(". ")
                    .append("ACCEPTED".equals(item.get("decision")) ? "ACCEPT" : "REJECT")
                    .append(" · ").append(shown.path("type").asText("").replace('_', ' '))
                    .append(" · ").append(title.isBlank()
                            ? "untitled proposal " + item.get("proposalId") : quoted(title)).append('\n');
            if (item.containsKey("insightSeverity")) {
                text.append("   Severity chosen by the assistant: ").append(item.get("insightSeverity")).append('\n');
            }
            if (item.containsKey("comment")) {
                text.append("   Comment written by the assistant: ")
                        .append(quote((String) item.get("comment"))).append('\n');
            }
        }
        return text.toString();
    }

    private static String quoted(String untrusted) {
        String line = singleLine(untrusted);
        int length = line.codePointCount(0, line.length());
        return quote(length <= MAX_TITLE ? line : line.substring(0, line.offsetByCodePoints(0, MAX_TITLE)) + "…");
    }

    /** The text cannot close its own quotation marks and pass for a line written by DevLog. */
    private static String quote(String line) {
        return "«" + line.replace('«', '‹').replace('»', '›') + "»";
    }

    /** Removes line breaks, control, formatting and bidirectional characters. */
    private static String singleLine(@Nullable String untrusted) {
        return untrusted == null ? "" : untrusted.replaceAll("[\\p{C}\\p{Z}\\s]+", " ").strip();
    }

    private String notRecorded(String reason, String explanation) {
        return objectMapper.writeValueAsString(Map.of("status", "NOT_RECORDED", "reason", reason,
                "message", "No decision was recorded. " + explanation));
    }
}
