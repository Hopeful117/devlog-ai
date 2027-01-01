package hopefull117.devlogai_mcp.mcp_server.client;

import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.service.annotation.GetExchange;
import org.springframework.web.service.annotation.HttpExchange;
import org.springframework.web.service.annotation.PostExchange;

import java.util.Map;
import java.util.UUID;

/**
 * Mutation-capable client for DevLog backend endpoints not covered by the
 * read-only {@link DevlogResourceClient}. Used by tools that create or update
 * domain objects (projects, sources).
 */
@HttpExchange("/api/v1")
public interface DevlogAdminClient {

    @GetExchange("/projects/{slug}")
    String getProjectBySlug(@PathVariable("slug") String slug);

    @GetExchange("/projects/{slug}")
    String getProjectBySlugAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("slug") String slug
    );

    @PostExchange("/project-history/repositories/{repositoryId}/imports")
    String importProjectHistoryAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("repositoryId") UUID repositoryId,
            @RequestParam(value = "revision", required = false) String revision
    );

    @PostExchange("/projects/{projectId}/understanding-executions")
    String executeProjectUnderstandingAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @RequestBody Map<String, Object> request
    );

    @GetExchange("/analyses/{analysisId}")
    String getAnalysisAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @RequestHeader(value = "X-DevLog-Delegation", required = false) String delegation,
            @PathVariable("analysisId") UUID analysisId
    );

    @GetExchange("/projects/{projectId}/freshness-checks/summary")
    String getProjectFreshnessSummaryAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @RequestHeader(value = "X-DevLog-Delegation", required = false) String delegation,
            @PathVariable("projectId") UUID projectId
    );

    @PostExchange("/projects/{projectId}/stories/synchronize")
    String synchronizeProjectStoriesAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @RequestParam(value = "revision", required = false) String revision
    );

    @PostExchange("/projects/{projectId}/stories")
    String registerStoryAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @RequestBody Map<String, Object> request
    );

    @PostExchange("/projects/{projectId}/stories/{storyId}/start")
    String startStoryImplementationAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("storyId") UUID storyId,
            @RequestBody Map<String, Object> request
    );

    @PostExchange("/projects/{projectId}/stories/{storyId}/complete")
    String completeStoryImplementationAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("storyId") UUID storyId,
            @RequestBody Map<String, Object> request
    );

    @GetExchange("/projects/{projectId}/stories")
    String listProjectStoriesAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @RequestHeader(value = "X-DevLog-Delegation", required = false) String delegation,
            @PathVariable("projectId") UUID projectId
    );

    @PostExchange("/projects/{projectId}/client-confirmed-decisions/preview")
    String previewClientConfirmedDecisions(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @RequestBody Map<String, Object> request
    );

    @PostExchange("/projects/{projectId}/client-confirmed-decisions")
    String submitClientConfirmedDecisions(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @RequestBody Map<String, Object> request
    );

    // --- Story 0322: project administration confirmed in the client (caller's own token) ---

    @GetExchange("/project-administration/projects")
    String listAdministeredProjects(@RequestHeader("Authorization") String authorization);

    @PostExchange("/project-administration/preview")
    String previewProjectOperation(
            @RequestHeader("Authorization") String authorization, @RequestBody Map<String, Object> request);

    @PostExchange("/project-administration/operations")
    String submitProjectOperation(
            @RequestHeader("Authorization") String authorization, @RequestBody Map<String, Object> request);

    @PostExchange("/project-administration/creations/preview")
    String previewProjectCreation(
            @RequestHeader("Authorization") String authorization, @RequestBody Map<String, Object> request);

    @PostExchange("/project-administration/creations")
    String createConfirmedProject(
            @RequestHeader("Authorization") String authorization, @RequestBody Map<String, Object> request);

    // --- Story 0270 Phase A3: agent-drivable ADR activation (caller's own token; backend enforces authorization) ---

    @GetExchange("/projects/{projectId}/sources/{sourceId}/retrieval/adr/readiness")
    String adrIndexingReadinessAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @GetExchange("/projects/{projectId}/sources/{sourceId}/retrieval/adr/plan")
    String adrIndexingPlanAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @PostExchange("/projects/{projectId}/sources/{sourceId}/retrieval/adr/backfill")
    String startAdrIndexingAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @GetExchange("/projects/{projectId}/sources/{sourceId}/retrieval/adr/status")
    String adrIndexingStatusAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    // --- Story 0313: Engineering Story index (same token forwarding, separate endpoints) ---

    @GetExchange("/projects/{projectId}/sources/{sourceId}/retrieval/stories/readiness")
    String storyIndexingReadinessAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @PostExchange("/projects/{projectId}/sources/{sourceId}/retrieval/stories/backfill")
    String startStoryIndexingAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @GetExchange("/projects/{projectId}/sources/{sourceId}/retrieval/stories/status")
    String storyIndexingStatusAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @PathVariable("projectId") UUID projectId,
            @PathVariable("sourceId") UUID sourceId);

    @PostExchange("/admin/retrieval/embedding-quota-suspension/resume")
    String resumeEmbeddingQuotaAuthenticated(
            @RequestHeader("Authorization") String authorization,
            @RequestBody Map<String, Object> request);

    // --- Story 0327: installation settings ---

    @GetExchange("/installation-settings/story-context-output-allowance")
    String getOutputAllowance(@RequestHeader("Authorization") String authorization);

    @PostExchange("/installation-settings/story-context-output-allowance/client-confirmed-changes")
    String changeConfirmedOutputAllowance(
            @RequestHeader("Authorization") String authorization, @RequestBody Map<String, Object> request);
}
