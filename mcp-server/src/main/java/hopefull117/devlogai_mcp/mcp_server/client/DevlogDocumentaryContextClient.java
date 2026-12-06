package hopefull117.devlogai_mcp.mcp_server.client;

import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.service.annotation.GetExchange;
import org.springframework.web.service.annotation.HttpExchange;

import java.util.List;
import java.util.UUID;

@HttpExchange("/api/v1")
public interface DevlogDocumentaryContextClient {
    @GetExchange("/projects" + DocumentaryEngineeringContext.PROJECT_ROUTE)
    DocumentaryEngineeringContext lookup(
            @PathVariable("projectSlug") String projectSlug,
            @RequestParam("executionMode") String executionMode,
            @RequestParam("intent") String intent,
            @RequestParam(value = "files", required = false) List<String> files,
            @RequestParam(value = "storyId", required = false) UUID storyId,
            @RequestParam(value = "question", required = false) String question,
            @RequestParam(value = "revision", required = false) String revision,
            @RequestHeader("Authorization") String authorization,
            @RequestHeader(value = "X-DevLog-Delegation", required = false) String delegation);
}
