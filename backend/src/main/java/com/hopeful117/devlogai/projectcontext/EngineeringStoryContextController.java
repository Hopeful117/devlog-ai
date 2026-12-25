package com.hopeful117.devlogai.projectcontext;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

@RestController
@RequiredArgsConstructor
public class EngineeringStoryContextController {

    private final EngineeringStoryContextService engineeringStoryContextService;
    private final ProjectRouteAccess access;

    @GetMapping("/api/projects/{projectId}/engineering-story-context")
    public ResponseEntity<Object> getEngineeringStoryContext(
            @PathVariable UUID projectId,
            @RequestParam(required = false) String description,
            @RequestParam(required = false) String detail,
            HttpServletRequest httpRequest) {
        return buildContext(projectId, description, detail, httpRequest);
    }

    @PostMapping(
            value = "/api/projects/{projectId}/engineering-story-context",
            consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<Object> createEngineeringStoryContext(
            @PathVariable UUID projectId,
            @RequestBody EngineeringStoryContextRequest request,
            @RequestParam(required = false) String detail,
            HttpServletRequest httpRequest) {
        return buildContext(projectId, request.description(), detail, httpRequest);
    }

    private ResponseEntity<Object> buildContext(
            UUID projectId, String description, String detail, HttpServletRequest httpRequest) {
        // Before the build, which can synchronize the Git source.
        access.requireRead(httpRequest, projectId, "Project", projectId);
        EngineeringStoryContextDetail mode = EngineeringStoryContextDetail.parse(detail);
        Object response = mode == EngineeringStoryContextDetail.FULL
                ? engineeringStoryContextService.buildWithRepositoryContext(
                        projectId, description)
                : engineeringStoryContextService.buildAgentWithRepositoryContext(
                        projectId, description);
        return ResponseEntity.ok(response);
    }
}
