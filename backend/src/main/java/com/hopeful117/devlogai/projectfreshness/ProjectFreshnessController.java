package com.hopeful117.devlogai.projectfreshness;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import com.hopeful117.devlogai.followup.RepositoryFollowUpService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/projects/{projectId}/freshness-checks")
public class ProjectFreshnessController {
    private final ProjectFreshnessService service;
    private final RepositoryFollowUpService followUps;
    private final ProjectRouteAccess access;

    @PostMapping
    public ProjectFreshnessResponse check(@PathVariable UUID projectId,
            @Valid @RequestBody ProjectFreshnessCheckRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> projectId, "Project", projectId);
        return service.check(projectId, request.sourceId());
    }

    @GetMapping("/latest")
    public ResponseEntity<ProjectFreshnessResponse> latest(@PathVariable UUID projectId,
            @RequestParam UUID sourceId, HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return service.latest(projectId, sourceId).map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }

    @GetMapping("/summary")
    public ProjectFreshnessOverview summary(@PathVariable UUID projectId, HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ProjectFreshnessOverview.of(service.summary(projectId), followUps.followUps(projectId));
    }
}
