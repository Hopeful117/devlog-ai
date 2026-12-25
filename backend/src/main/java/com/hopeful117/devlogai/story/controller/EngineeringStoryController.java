package com.hopeful117.devlogai.story.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.story.dto.request.CompleteStoryRequest;
import com.hopeful117.devlogai.story.dto.request.CreateEngineeringStoryRequest;
import com.hopeful117.devlogai.story.dto.request.StartStoryRequest;
import com.hopeful117.devlogai.story.dto.response.EngineeringStoryResponse;
import com.hopeful117.devlogai.story.service.EngineeringStoryService;
import com.hopeful117.devlogai.story.service.StoryCatalogSynchronizationResult;
import com.hopeful117.devlogai.story.service.StoryCatalogSynchronizationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/projects/{projectId}/stories")
@RequiredArgsConstructor
public class EngineeringStoryController {

    private final EngineeringStoryService storyService;
    private final StoryCatalogSynchronizationService storyCatalogSynchronizationService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<EngineeringStoryResponse> register(
            @PathVariable UUID projectId,
            @Valid @RequestBody CreateEngineeringStoryRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwnerOrAgent(httpRequest, () -> projectId, "Project", projectId);

        request.setProjectId(projectId);
        EngineeringStoryResponse response = storyService.register(request);

        URI location = URI.create(
                "/api/v1/projects/" + projectId + "/stories/" + response.id());

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @PostMapping("/{storyId}/start")
    public ResponseEntity<EngineeringStoryResponse> startImplementation(
            @PathVariable UUID projectId,
            @PathVariable UUID storyId,
            @Valid @RequestBody StartStoryRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwnerOrAgent(httpRequest, () -> projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyService.startImplementation(storyId, projectId, request));
    }

    @PostMapping("/{storyId}/complete")
    public ResponseEntity<EngineeringStoryResponse> complete(
            @PathVariable UUID projectId,
            @PathVariable UUID storyId,
            @Valid @RequestBody CompleteStoryRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwnerOrAgent(httpRequest, () -> projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyService.complete(storyId, projectId, request));
    }

    @GetMapping("/{storyId}")
    public ResponseEntity<EngineeringStoryResponse> getById(
            @PathVariable UUID projectId,
            @PathVariable UUID storyId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyService.getById(storyId, projectId));
    }

    @GetMapping("/resolve")
    public ResponseEntity<EngineeringStoryResponse> resolveByNumber(
            @PathVariable UUID projectId,
            @RequestParam Integer storyNumber,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyService.resolveByNumber(projectId, storyNumber));
    }

    @PostMapping("/synchronize")
    public ResponseEntity<StoryCatalogSynchronizationResult> synchronize(
            @PathVariable UUID projectId,
            @RequestParam(required = false) String revision,
            HttpServletRequest httpRequest) {
        access.requireOwnerOrAgent(httpRequest, () -> projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyCatalogSynchronizationService.synchronize(projectId, revision));
    }

    @GetMapping
    public ResponseEntity<List<EngineeringStoryResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                storyService.getByProject(projectId));
    }
}
