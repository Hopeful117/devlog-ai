package com.hopeful117.devlogai.deliverable.controller;

import com.hopeful117.devlogai.analysis.service.AnalysisService;
import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.deliverable.dto.CreateDeliverableRequest;
import com.hopeful117.devlogai.deliverable.dto.DeliverableResponse;
import com.hopeful117.devlogai.deliverable.service.DeliverableService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/deliverables")
@RequiredArgsConstructor
public class DeliverableController {
    private final DeliverableService service;
    private final AnalysisService analysisService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<DeliverableResponse> generate(@Valid @RequestBody CreateDeliverableRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::projectId, "Project", request.projectId());
        DeliverableResponse response = service.generate(request);
        return ResponseEntity.created(URI.create("/api/v1/deliverables/" + response.id())).body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<DeliverableResponse> get(@PathVariable UUID id, HttpServletRequest httpRequest) {
        DeliverableResponse response = service.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Deliverable", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<DeliverableResponse>> byProject(@PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(service.getByProject(projectId));
    }

    @GetMapping("/analysis/{analysisId}")
    public ResponseEntity<List<DeliverableResponse>> byAnalysis(@PathVariable UUID analysisId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(analysisId).projectId(), "Analysis", analysisId);
        return ResponseEntity.ok(service.getByAnalysis(analysisId));
    }
}
