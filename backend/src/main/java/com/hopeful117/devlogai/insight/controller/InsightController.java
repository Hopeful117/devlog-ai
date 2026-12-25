package com.hopeful117.devlogai.insight.controller;

import com.hopeful117.devlogai.analysis.service.AnalysisService;
import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.insight.dto.response.InsightResponse;
import com.hopeful117.devlogai.insight.dto.response.InsightDuplicateAuditResponse;
import com.hopeful117.devlogai.insight.entity.InsightSeverity;
import com.hopeful117.devlogai.insight.entity.InsightType;
import com.hopeful117.devlogai.insight.service.InsightService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/insights")
public class InsightController {

    private final InsightService insightService;
    private final AnalysisService analysisService;
    private final ProjectRouteAccess access;

    @GetMapping("/{id}")
    public ResponseEntity<InsightResponse> getById(
            @PathVariable UUID id,
            HttpServletRequest httpRequest) {
        InsightResponse response = insightService.getById(id);
        access.requireRead(httpRequest, response.projectId(), "Insight", id);
        return ResponseEntity.ok(response);
    }

    @GetMapping("/project/{projectId}")
    public ResponseEntity<List<InsightResponse>> getByProject(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                insightService.getByProject(projectId)
        );
    }

    @GetMapping("/analysis/{analysisId}")
    public ResponseEntity<List<InsightResponse>> getByAnalysis(
            @PathVariable UUID analysisId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, analysisService.getById(analysisId).projectId(), "Analysis", analysisId);
        return ResponseEntity.ok(
                insightService.getByAnalysis(analysisId)
        );
    }

    @GetMapping("/project/{projectId}/type/{type}")
    public ResponseEntity<List<InsightResponse>> getByProjectAndType(
            @PathVariable UUID projectId,
            @PathVariable InsightType type,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                insightService.getByProjectAndType(
                        projectId,
                        type
                )
        );
    }

    @GetMapping("/project/{projectId}/severity/{severity}")
    public ResponseEntity<List<InsightResponse>> getByProjectAndSeverity(
            @PathVariable UUID projectId,
            @PathVariable InsightSeverity severity,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                insightService.getByProjectAndSeverity(
                        projectId,
                        severity
                )
        );
    }

    @GetMapping(
            "/project/{projectId}/type/{type}/severity/{severity}"
    )
    public ResponseEntity<List<InsightResponse>>
    getByProjectAndTypeAndSeverity(
            @PathVariable UUID projectId,
            @PathVariable InsightType type,
            @PathVariable InsightSeverity severity,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                insightService.getByProjectAndTypeAndSeverity(
                        projectId,
                        type,
                        severity
                )
        );
    }

    @GetMapping("/project/{projectId}/duplicate-audit")
    public ResponseEntity<InsightDuplicateAuditResponse> getDuplicateAudit(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(
                insightService.getDuplicateAudit(projectId)
        );
    }
}
