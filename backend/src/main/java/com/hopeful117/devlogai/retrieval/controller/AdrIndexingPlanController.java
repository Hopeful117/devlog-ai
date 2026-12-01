package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanResponse;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanService;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/** Story 0269: owner-only, admin-gated dry run of ADR indexing. No provider call. */
@RestController
@RequiredArgsConstructor
public class AdrIndexingPlanController {

    private final AuthenticatedPrincipalResolver principalResolver;
    private final AdrIndexingPlanService service;

    @GetMapping("/api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/plan")
    public ResponseEntity<AdrIndexingPlanResponse> plan(
            @PathVariable UUID projectId,
            @PathVariable UUID sourceId,
            HttpServletRequest request) {
        AuthenticatedPrincipal principal = principalResolver.resolve(request)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(service.plan(principal, projectId, sourceId));
    }
}
