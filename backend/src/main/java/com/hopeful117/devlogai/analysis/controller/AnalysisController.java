package com.hopeful117.devlogai.analysis.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.analysis.communication.AnalysisCommunicationResponse;
import com.hopeful117.devlogai.analysis.communication.AnalysisCommunicationUseCase;
import com.hopeful117.devlogai.analysis.dto.request.CreateAnalysisRequest;
import com.hopeful117.devlogai.analysis.dto.response.AnalysisResponse;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.analysis.evidence.dto.AiTaskSelectedEvidenceResponse;
import com.hopeful117.devlogai.analysis.evidence.service.AiTaskSelectedEvidenceService;
import com.hopeful117.devlogai.analysis.result.dto.AnalysisResultResponse;
import com.hopeful117.devlogai.analysis.result.service.AnalysisResultQueryService;
import com.hopeful117.devlogai.analysis.service.AnalysisService;
import com.hopeful117.devlogai.analysis.workflow.AnalysisWorkflowService;
import com.hopeful117.devlogai.analysis.workflow.dto.AnalysisWorkflowResult;
import com.hopeful117.devlogai.analysis.diagnostics.dto.AnalysisDiagnosticsResponse;
import com.hopeful117.devlogai.analysis.diagnostics.dto.CollectionWarningResponse;
import com.hopeful117.devlogai.analysis.diagnostics.service.AnalysisDiagnosticsService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.net.URI;
import java.util.List;
import java.util.UUID;
import java.util.Map;

@RestController
@RequestMapping("/api/v1/analyses")
@RequiredArgsConstructor
public class AnalysisController {
    private final AnalysisService analysisService;
    private final AnalysisWorkflowService analysisWorkflowService;
    private final AnalysisDiagnosticsService analysisDiagnosticsService;
    private final AiTaskSelectedEvidenceService aiTaskSelectedEvidenceService;
    private final AnalysisResultQueryService analysisResultQueryService;
    private final AnalysisCommunicationUseCase analysisCommunicationUseCase;
    private final AuthenticatedPrincipalResolver principalResolver;
    private final ProjectRouteAccess access;

    @GetMapping("/{id}/selected-evidence")
    public ResponseEntity<AiTaskSelectedEvidenceResponse> getSelectedEvidence(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(aiTaskSelectedEvidenceService.getSelectedEvidence(id));
    }

    @GetMapping("/{id}/diagnostics")
    public ResponseEntity<AnalysisDiagnosticsResponse> getDiagnostics(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(analysisDiagnosticsService.getDiagnostics(id));
    }

    @GetMapping("/{id}/warnings")
    public ResponseEntity<List<CollectionWarningResponse>> getWarnings(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(analysisDiagnosticsService.getWarnings(id));
    }

    @GetMapping("/{id}/context")
    public ResponseEntity<Map<String, Object>> getContext(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(analysisDiagnosticsService.getContext(id));
    }

    @GetMapping("/{id}/result")
    public ResponseEntity<AnalysisResultResponse> getResult(
            @PathVariable UUID id, HttpServletRequest httpRequest) {
        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(analysisResultQueryService.getResult(id, principal));
    }

    @PostMapping("/{id}/communicate")
    public ResponseEntity<AnalysisCommunicationResponse> communicate(@PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(analysisCommunicationUseCase.execute(id));
    }

    @PostMapping
    public ResponseEntity<AnalysisResponse> create(
            @Valid @RequestBody CreateAnalysisRequest request,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, request::getProjectId, "Project", request.getProjectId());
        AnalysisResponse response =
                analysisService.create(request);

        URI location = URI.create(
                "/api/v1/analyses/" + response.id()
        );

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @GetMapping("/{id}")
    public ResponseEntity<AnalysisResponse> getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        AnalysisResponse response = analysisService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Analysis", id);
        return ResponseEntity.ok(response);
    }

    @PostMapping("/{id}/workflow")
    public ResponseEntity<AnalysisWorkflowResult> startWorkflow(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        access.requireOwner(httpRequest, () -> analysisService.getById(id).projectId(), "Analysis", id);
        return ResponseEntity.ok(
                analysisWorkflowService.start(id)
        );
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<AnalysisResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                analysisService.getByProject(projectId)
        );
    }

    @GetMapping("/project/{projectId}/type/{type}")
    public ResponseEntity<List<AnalysisResponse>> getByProjectAndType(
            @PathVariable UUID projectId,
            @PathVariable AnalysisType type,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                analysisService.getByProjectAndType(
                        projectId,
                        type
                )
        );
    }

    @GetMapping("/project/{projectId}/status/{status}")
    public ResponseEntity<List<AnalysisResponse>> getByProjectAndStatus(
            @PathVariable UUID projectId,
            @PathVariable AnalysisStatus status,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                analysisService.getByProjectAndStatus(
                        projectId,
                        status
                )
        );
    }
}
