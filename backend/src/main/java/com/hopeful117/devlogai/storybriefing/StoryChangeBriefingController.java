package com.hopeful117.devlogai.storybriefing;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/projects")
public class StoryChangeBriefingController {
    private final StoryChangeBriefingService service;
    private final ProjectService projectService;
    private final ProjectRouteAccess access;

    @GetMapping("/{projectSlug}/stories/{storyId}/change-briefing")
    public ResponseEntity<StoryChangeBriefing> get(
            @PathVariable String projectSlug, @PathVariable UUID storyId,
            @RequestParam(required = false) String description,
            HttpServletRequest httpRequest) {
        // Before the build, which can synchronize the Git source.
        if (!access.canRead(httpRequest, projectService.getBySlugForCoreAuthorization(projectSlug).getId())) {
            throw new EntityNotFoundException("Project", projectSlug);
        }
        return ResponseEntity.ok(service.build(projectSlug, storyId, description));
    }
}
