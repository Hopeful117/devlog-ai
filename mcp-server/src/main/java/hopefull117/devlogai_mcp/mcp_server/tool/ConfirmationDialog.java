package hopefull117.devlogai_mcp.mcp_server.tool;

import hopefull117.devlogai_mcp.mcp_server.service.CoreCallPolicy;
import io.modelcontextprotocol.spec.McpError;
import org.springframework.ai.mcp.annotation.context.McpSyncRequestContext;
import org.springframework.lang.Nullable;
import org.springframework.web.client.RestClientResponseException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.function.Supplier;

/** What the tools that wait for a confirmation in the client share (ADR-094 D2, ADR-095 D1). */
final class ConfirmationDialog {
    private static final int MAX_TEXT = 160;

    private ConfirmationDialog() {
    }

    static boolean available(@Nullable McpSyncRequestContext context) {
        if (context == null || !context.elicitEnabled()) return false;
        var elicitation = context.clientCapabilities().elicitation();
        // An empty capability means form support; a client may also declare URL support only.
        return elicitation.form() != null || elicitation.url() == null;
    }

    static String quoted(String untrusted) {
        String line = singleLine(untrusted);
        int length = line.codePointCount(0, line.length());
        return quote(length <= MAX_TEXT ? line : line.substring(0, line.offsetByCodePoints(0, MAX_TEXT)) + "…");
    }

    /** The text cannot close its own quotation marks and pass for a line written by DevLog. */
    static String quote(String line) {
        return "«" + line.replace('«', '‹').replace('»', '›') + "»";
    }

    /** Removes line breaks, control, formatting and bidirectional characters. */
    static String singleLine(@Nullable String untrusted) {
        return untrusted == null ? "" : untrusted.replaceAll("[\\p{C}\\p{Z}\\s]+", " ").strip();
    }

    /** Core's own refusals say what was refused and why; other failures keep the shared mapping. */
    static McpError refusal(ObjectMapper json, Exception exception, String forbiddenCode, String refusedCode,
                            Supplier<McpError> otherwise) {
        if (exception instanceof McpError error) return error;
        if (exception instanceof RestClientResponseException response) {
            try {
                JsonNode body = json.readTree(response.getResponseBodyAsString());
                String code = body.path("code").asText("");
                if (code.equals(forbiddenCode)) {
                    return CoreCallPolicy.coreAuthorizationFailed(body.path("message").asText());
                }
                if (code.equals(refusedCode)) {
                    return CoreCallPolicy.coreConflict(body.path("message").asText());
                }
            } catch (RuntimeException notJson) {
                // A proxy answer: use the shared mapping.
            }
        }
        return otherwise.get();
    }
}
