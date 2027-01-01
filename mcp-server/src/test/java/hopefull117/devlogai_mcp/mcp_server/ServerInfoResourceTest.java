package hopefull117.devlogai_mcp.mcp_server;

import hopefull117.devlogai_mcp.mcp_server.resource.ServerInfoResource;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(properties = "spring.autoconfigure.exclude="
        + "org.springframework.boot.jdbc.autoconfigure.DataSourceAutoConfiguration,"
        + "org.springframework.boot.hibernate.autoconfigure.HibernateJpaAutoConfiguration,"
        + "org.springframework.boot.flyway.autoconfigure.FlywayAutoConfiguration")
class ServerInfoResourceTest {

    @Autowired
    private ServerInfoResource serverInfoResource;

    @Autowired
    private ObjectMapper objectMapper;

    @Test
    void shouldReturnServerInfo() {
        JsonNode result = objectMapper.readTree(serverInfoResource.getServerInfo());

        assertThat(result.path("name").asText()).isEqualTo("devlog-mcp");
        assertThat(result.path("version").asText()).isEqualTo("0.1.0");
         assertThat(result.path("status").asText()).isEqualTo("ready");
         assertThat(names(result.path("tools"))).containsExactly(
                 "analyze_story_context",
                 "approve_bounded_live_evaluation_authorization",
                 "archive_project",
                 "complete_story_implementation",
                 "consume_bounded_live_evaluation_authorization",
                 "decide_proposals",
                 "delete_project",
                 "devlog_story_agent",
                 "get_adr_indexing_readiness",
                 "get_adr_indexing_status",
                 "get_bounded_live_evaluation_authorization",
                 "get_bounded_live_evaluation_preparation",
                "get_devlog_context_trace",
                "get_documentary_engineering_context",
                "get_engineering_context",
                "get_project_baseline_status",
                "get_proposal_review",
                 "get_story_context_output_allowance",
                "get_story_indexing_readiness",
                "get_story_indexing_status",
                "list_pending_proposals",
                "list_project_stories",
                "list_projects",
                "open_devlog_companion",
                "plan_adr_indexing",
                "prepare_bounded_live_evaluation",
                "refresh_project_baseline",
                 "register_engineering_story",
                 "register_project",
                 "request_bounded_live_evaluation_authorization",
                 "resolve_engineering_story",
                "resume_embedding_quota",
                "search_project_history",
                "set_project_source_active",
                "set_source_document_roots",
                "set_story_context_output_allowance",
                 "start_adr_indexing",
                 "start_story_implementation",
                "start_story_indexing",
                 "story_context_agent_follow_up_authenticated",
                 "story_context_agent_get_investigation_trace_authenticated",
                  "story_context_agent_get_projection",
                  "story_context_agent_get_result_authenticated",
                   "story_context_agent_get_snapshot_authenticated",
                "story_context_agent_prepare_task_binding",
                "story_context_agent_submit_task",
                "sync_project_history",
                "sync_project_stories");
        assertThat(values(result.path("tools"), "description"))
                .allSatisfy(description -> assertThat(description).isNotBlank());
        assertThat(result.path("prompts").isArray()).isTrue();
        assertThat(result.path("prompts")).isEmpty();
        assertThat(names(result.path("resources"))).containsExactly(
                "devlog-companion-app",
                "evidence-resolution",
                "project-commit-context",
                "project-context",
                "project-decision",
                "project-engineering-event",
                "project-freshness",
                "project-insight",
                "project-story",
                "projects",
                "server-info",
                "story-change-briefing");
        assertThat(values(result.path("resources"), "uri"))
                .contains("devlog://server/info")
                .contains("devlog://evidence/{reference}")
                .contains("devlog://projects/{projectSlug}/stories/{storyId}");
        assertThat(values(result.path("resources"), "description"))
                .allSatisfy(description -> assertThat(description).isNotBlank());
    }

    private static List<String> names(JsonNode capabilities) {
        return values(capabilities, "name").stream().sorted().toList();
    }

    private static List<String> values(JsonNode capabilities, String field) {
        List<String> values = new ArrayList<>();
        capabilities.forEach(capability -> values.add(capability.path(field).asText()));
        return values;
    }
}
