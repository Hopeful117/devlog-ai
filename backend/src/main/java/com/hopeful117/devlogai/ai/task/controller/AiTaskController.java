package com.hopeful117.devlogai.ai.task.controller;

import com.hopeful117.devlogai.analysis.service.AnalysisService;
import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.ai.task.dto.request.CreateAiTaskRequest;
import com.hopeful117.devlogai.ai.task.dto.request.FailAiTaskRequest;
import com.hopeful117.devlogai.ai.task.dto.request.SubmitAiTaskRequest;
import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.service.AiTaskService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/ai-tasks")
@RequiredArgsConstructor
public class AiTaskController {

    private final AiTaskService aiTaskService;
    private final AnalysisService analysisService;
    private final ProjectRouteAccess access;

    @PostMapping
    public ResponseEntity<AiTaskResponse> create(
            @Valid @RequestBody CreateAiTaskRequest request,
            HttpServletRequest httpRequest
    ) {
        access.requireOwner(httpRequest, () -> projectOf(request.analysisId()), "Analysis", request.analysisId());
        AiTaskResponse response = aiTaskService.create(request);
        URI location = URI.create("/api/v1/ai-tasks/" + response.id());

        return ResponseEntity.created(location).body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<AiTaskResponse> getById(@PathVariable UUID id, HttpServletRequest httpRequest) {
        AiTaskResponse response = aiTaskService.getById(id);
        access.requireRead(httpRequest, projectOf(response.analysisId()), "AI task", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/correlation/{correlationId}")
    public ResponseEntity<AiTaskResponse> getByCorrelationId(
            @PathVariable UUID correlationId,
            HttpServletRequest httpRequest
    ) {
        AiTaskResponse response = aiTaskService.getByCorrelationId(correlationId);
        access.requireRead(httpRequest, projectOf(response.analysisId()), "AI task correlation", correlationId);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/analysis/{analysisId}")
    public ResponseEntity<List<AiTaskResponse>> getByAnalysisId(
            @PathVariable UUID analysisId,
            HttpServletRequest httpRequest
    ) {
        access.requireRead(httpRequest, projectOf(analysisId), "Analysis", analysisId);
        return ResponseEntity.ok(aiTaskService.getByAnalysisId(analysisId));
    }

    @PostMapping("/{id}/submit")
    public ResponseEntity<AiTaskResponse> submit(
            @PathVariable UUID id,
            @Valid @RequestBody SubmitAiTaskRequest request,
            HttpServletRequest httpRequest
    ) {
        requireTaskOwner(httpRequest, id);
        return ResponseEntity.ok(aiTaskService.submit(id, request));
    }

    @PostMapping("/{id}/start")
    public ResponseEntity<AiTaskResponse> startProcessing(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        requireTaskOwner(httpRequest, id);
        return ResponseEntity.ok(aiTaskService.startProcessing(id));
    }

    @PostMapping("/{id}/complete")
    public ResponseEntity<AiTaskResponse> complete(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        requireTaskOwner(httpRequest, id);
        return ResponseEntity.ok(aiTaskService.complete(id));
    }

    @PostMapping("/{id}/fail")
    public ResponseEntity<AiTaskResponse> fail(
            @PathVariable UUID id,
            @Valid @RequestBody FailAiTaskRequest request,
            HttpServletRequest httpRequest
    ) {
        requireTaskOwner(httpRequest, id);
        return ResponseEntity.ok(aiTaskService.fail(id, request));
    }

    private void requireTaskOwner(HttpServletRequest httpRequest, UUID id) {
        access.requireOwner(httpRequest, () -> projectOf(aiTaskService.getById(id).analysisId()), "AI task", id);
    }

    private UUID projectOf(UUID analysisId) {
        return analysisService.getById(analysisId).projectId();
    }
}
