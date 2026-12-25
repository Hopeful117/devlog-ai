package com.hopeful117.devlogai.decision.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.decision.dto.request.CreateDecisionRequest;
import com.hopeful117.devlogai.decision.dto.request.UpdateDecisionRequest;
import com.hopeful117.devlogai.decision.dto.response.DecisionResponse;
import com.hopeful117.devlogai.decision.service.DecisionService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/decisions")
@RequiredArgsConstructor
public class DecisionController {
    private final DecisionService decisionService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<DecisionResponse> create(
            @Valid @RequestBody CreateDecisionRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());
        DecisionResponse response =
                decisionService.create(request);

        URI location = URI.create(
                "/api/v1/decisions/" + response.id()
        );

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<DecisionResponse> getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        DecisionResponse response = decisionService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Decision", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<DecisionResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                decisionService.getByProject(projectId)
        );
    }

    @PutMapping("/{id}")
    public ResponseEntity<DecisionResponse> update(
            @PathVariable UUID id,
            @Valid @RequestBody UpdateDecisionRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> decisionService.getById(id).projectId(), "Decision", id);
        return ResponseEntity.ok(
                decisionService.update(id, request)
        );
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> decisionService.getById(id).projectId(), "Decision", id);
        decisionService.delete(id);

        return ResponseEntity.noContent().build();
    }
}
