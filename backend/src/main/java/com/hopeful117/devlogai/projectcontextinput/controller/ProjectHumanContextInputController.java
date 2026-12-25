package com.hopeful117.devlogai.projectcontextinput.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.projectcontextinput.dto.request.CreateProjectHumanContextInputRequest;
import com.hopeful117.devlogai.projectcontextinput.dto.response.ProjectHumanContextInputResponse;
import com.hopeful117.devlogai.projectcontextinput.service.ProjectHumanContextInputService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/projects/{projectId}/context-inputs")
public class ProjectHumanContextInputController {

    private final ProjectHumanContextInputService service;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<ProjectHumanContextInputResponse> create(
            @PathVariable UUID projectId,
            @Valid @RequestBody CreateProjectHumanContextInputRequest request,
            HttpServletRequest httpRequest
    ) {
        access.requireOwner(httpRequest, () -> projectId, "Project", projectId);
        ProjectHumanContextInputResponse response = service.create(projectId, request);
        return ResponseEntity.created(URI.create(
                "/api/v1/projects/" + projectId + "/context-inputs/" + response.id()))
                .body(response);
    }

    @GetMapping
    public ResponseEntity<List<ProjectHumanContextInputResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest
    ) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(service.getByProject(projectId));
    }

    @PatchMapping("/{inputId}/archive")
    public ResponseEntity<ProjectHumanContextInputResponse> archive(
            @PathVariable UUID projectId,
            @PathVariable UUID inputId,
            HttpServletRequest httpRequest
    ) {
        access.requireOwner(httpRequest, () -> projectId, "Project", projectId);
        return ResponseEntity.ok(service.archive(projectId, inputId));
    }
}
