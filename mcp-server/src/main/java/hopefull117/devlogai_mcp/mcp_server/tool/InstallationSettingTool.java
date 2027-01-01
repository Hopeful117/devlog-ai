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
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Supplier;

/**
 * Story 0327: reads and changes the installation's Story Context output allowance. A change is sent only
 * after the user confirms it in a dialog whose text is built here from the value read from Core.
 */
@Component
@RequiredArgsConstructor
public class InstallationSettingTool {
    private static final String CONFIRM = "confirm";
    private static final Logger log = LoggerFactory.getLogger(InstallationSettingTool.class);

    private final DevlogAdminClient adminClient;
    private final ObjectMapper objectMapper;
    private final McpAuthenticatedPrincipalProvider principalProvider;

    @McpTool(
            name = "get_story_context_output_allowance",
            annotations = @McpTool.McpAnnotations(
                    readOnlyHint = true, destructiveHint = false, idempotentHint = true, openWorldHint = false),
            description = "Reads the installation's output allowance, in tokens, for Story Context answers. Read-only."
    )
    public String getAllowance(McpSyncRequestContext requestContext) {
        return read(requestContext).toString();
    }

    @McpTool(
            name = "set_story_context_output_allowance",
            description = "Changes the installation's output allowance for Story Context answers, after the user "
                    + "confirms it in a dialog that DevLog opens in the client. It applies to all projects from the "
                    + "next request; a higher value uses more provider quota. "
                    + "Call it only when the user asked for it, and not again after a refusal unless they ask."
    )
    public String setAllowance(
            @McpToolParam(description = "New allowance in tokens, from 256 to 32768", required = true)
            int value,
            McpSyncRequestContext requestContext
    ) {
        if (value < 256 || value > 32_768) {
            throw ResourceSupport.invalidParams("value must be from 256 to 32768");
        }
        if (!ConfirmationDialog.available(requestContext)) {
            return unchanged("DIALOG_UNAVAILABLE", "This client cannot show the confirmation dialog. "
                    + "The installation operator can change the value in DevLog's settings page.");
        }
        JsonNode current = read(requestContext);
        if (!current.path("clientChange").asBoolean()) {
            return unchanged("NOT_ALLOWED", "This installation does not let a client change the value. "
                    + "The installation operator can change it in DevLog's settings page.");
        }
        Integer expected = current.path("value").isNumber() ? current.path("value").asInt() : null;
        if (expected != null && expected == value) {
            return unchanged("ALREADY_DONE", "The allowance already has this value.");
        }
        McpSchema.ElicitResult answer;
        try {
            answer = requestContext.elicit(McpSchema.ElicitFormRequest.builder(
                    dialog(expected, value), form()).build());
        } catch (RuntimeException failure) {
            // Timeout, disconnection or malformed answer: none of them is a confirmation.
            log.warn("Allowance confirmation ended without an answer: {}", failure.getClass().getSimpleName());
            return unchanged("NO_ANSWER", "No valid answer was received in time. An answer given later in that "
                    + "dialog is ignored.");
        }
        if (answer == null || answer.action() != McpSchema.ElicitResult.Action.ACCEPT) {
            return unchanged("REFUSED", "The user declined or closed the dialog.");
        }
        if (answer.content() == null || !Boolean.TRUE.equals(answer.content().get(CONFIRM))) {
            return unchanged("BOX_NOT_TICKED", "The user submitted the dialog without ticking the box.");
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("value", value);
        body.put("expectedValue", expected);
        try {
            JsonNode result = objectMapper.readTree(
                    adminClient.changeConfirmedOutputAllowance(bearerToken(requestContext), body));
            return objectMapper.writeValueAsString(Map.of("status", "DONE", "result", result));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.mapMutation(
                    exception, "Setting not found", "allowance change",
                    "Use get_story_context_output_allowance: the change is complete or absent."));
        }
    }

    private static String dialog(Integer current, int value) {
        return "DevLog — CHANGE the Story Context output allowance (all projects)\n"
                + "Current: " + (current == null ? "unusable configuration" : current + " tokens") + "\n"
                + "New: " + value + " tokens\n"
                + "A higher value uses more of the provider's quota."
                + (value < 2048 ? "\nBelow 2048 tokens, every Story Context request is refused." : "") + "\n";
    }

    private static Map<String, Object> form() {
        return Map.of(
                "type", "object",
                "properties", Map.of(CONFIRM, Map.of(
                        "type", "boolean",
                        "title", "I confirm this change",
                        "description", "It can be changed again later.")),
                "required", java.util.List.of(CONFIRM));
    }

    private JsonNode read(McpSyncRequestContext context) {
        try {
            return objectMapper.readTree(adminClient.getOutputAllowance(bearerToken(context)));
        } catch (Exception exception) {
            throw refusal(exception, () -> CoreCallPolicy.map(
                    exception, "Setting not found", false, "reading the allowance"));
        }
    }

    private String unchanged(String status, String message) {
        return objectMapper.writeValueAsString(Map.of("status", status, "changed", false, "message", message));
    }

    private McpError refusal(Exception exception, Supplier<McpError> otherwise) {
        return ConfirmationDialog.refusal(objectMapper, exception,
                "INSTALLATION_SETTING_FORBIDDEN", "CONFLICT", otherwise);
    }

    /** Read again after the dialog, because the token may have been renewed while the user was reading. */
    private String bearerToken(McpSyncRequestContext context) {
        return principalProvider.currentPrincipal(context)
                .map(McpAuthenticatedPrincipalProvider.McpPrincipal::bearerToken)
                .filter(token -> !token.isBlank())
                .orElseThrow(() -> ResourceSupport.unauthenticated(
                        "Authentication is required for installation settings. Nothing was changed."));
    }
}
