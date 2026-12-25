package com.hopeful117.devlogai.milestone.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.milestone.dto.request.CreateMilestoneRequest;
import com.hopeful117.devlogai.milestone.dto.response.MilestoneResponse;
import com.hopeful117.devlogai.milestone.entity.MilestoneStatus;
import com.hopeful117.devlogai.milestone.service.MilestoneService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/milestones")
@RequiredArgsConstructor
public class MilestoneController {
    private final MilestoneService milestoneService;
    private final ProjectRouteAccess access;


    @PostMapping
    public ResponseEntity<MilestoneResponse> create(
            @Valid @RequestBody CreateMilestoneRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());

        MilestoneResponse response =
                milestoneService.create(request);

        URI location = URI.create(
                "/api/v1/milestones/" + response.id()
        );

        return ResponseEntity
                .created(location)
                .body(response);
    }


    @GetMapping("/{id}")
    public ResponseEntity<MilestoneResponse> getById(
            @PathVariable UUID id, HttpServletRequest httpRequest) {
        MilestoneResponse response = milestoneService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Milestone", id);
        return ResponseEntity.ok(response);
    }


    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<MilestoneResponse>> getByProject(
            @PathVariable UUID projectId, HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                milestoneService.getByProject(projectId)
        );
    }


    @GetMapping("/project/{projectId}/status/{status}")
    public ResponseEntity<List<MilestoneResponse>> getByProjectAndStatus(
            @PathVariable UUID projectId,
            @PathVariable MilestoneStatus status,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                milestoneService.getByProjectAndStatus(
                        projectId,
                        status
                )
        );
    }
}
