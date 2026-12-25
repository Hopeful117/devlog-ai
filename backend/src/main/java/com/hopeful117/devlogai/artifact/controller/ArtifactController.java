package com.hopeful117.devlogai.artifact.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.artifact.dto.request.CreateArtifactRequest;
import com.hopeful117.devlogai.artifact.dto.response.ArtifactResponse;
import com.hopeful117.devlogai.artifact.entity.ArtifactType;
import com.hopeful117.devlogai.artifact.service.ArtifactService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/artifacts")
public class ArtifactController {
    private final ArtifactService artifactService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<ArtifactResponse> create(
            @Valid @RequestBody CreateArtifactRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());

        ArtifactResponse response =
                artifactService.create(request);


        URI location = URI.create(
                "/api/v1/artifacts/" + response.id()
        );


        return ResponseEntity
                .created(location)
                .body(response);
    }


    @GetMapping("/{id}")
    public ResponseEntity<ArtifactResponse> getById(
            @PathVariable UUID id, HttpServletRequest httpRequest) {
        ArtifactResponse response = artifactService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Artifact", id);
        return ResponseEntity.ok(response);
    }


    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<ArtifactResponse>> getByProject(
            @PathVariable UUID projectId, HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                artifactService.getByProject(projectId)
        );
    }


    @GetMapping("/project/{projectId}/type/{type}")
    public ResponseEntity<List<ArtifactResponse>> getByProjectAndType(
            @PathVariable UUID projectId,
            @PathVariable ArtifactType type,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                artifactService.getByProjectAndType(
                        projectId,
                        type
                )
        );
    }
}
