package com.hopeful117.devlogai.documentation.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.documentation.dto.request.CreateDocumentationRequest;
import com.hopeful117.devlogai.documentation.dto.response.DocumentationResponse;
import com.hopeful117.devlogai.documentation.entity.DocumentationType;
import com.hopeful117.devlogai.documentation.service.DocumentationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/documentations")
@RequiredArgsConstructor
public class DocumentationController {
    private final DocumentationService documentationService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<DocumentationResponse> create(
            @Valid @RequestBody CreateDocumentationRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());

        DocumentationResponse response =
                documentationService.create(request);


        URI location = URI.create(
                "/api/v1/documentations/" + response.id()
        );


        return ResponseEntity
                .created(location)
                .body(response);
    }


    @GetMapping("/{id}")
    public ResponseEntity<DocumentationResponse> getById(
            @PathVariable UUID id, HttpServletRequest httpRequest) {
        DocumentationResponse response = documentationService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Documentation", id);
        return ResponseEntity.ok(response);
    }


    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<DocumentationResponse>> getByProject(
            @PathVariable UUID projectId, HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                documentationService.getByProject(projectId)
        );
    }


    @GetMapping("/project/{projectId}/type/{type}")
    public ResponseEntity<List<DocumentationResponse>> getByProjectAndType(
            @PathVariable UUID projectId,
            @PathVariable DocumentationType type,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);

        return ResponseEntity.ok(
                documentationService.getByProjectAndType(
                        projectId,
                        type
                )
        );
    }
}
