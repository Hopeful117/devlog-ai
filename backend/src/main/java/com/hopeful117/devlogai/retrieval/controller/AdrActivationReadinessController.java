package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessService;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/** Story 0270: owner-only, read-only activation readiness. Never calls an embedding provider. */
@RestController
@RequiredArgsConstructor
public class AdrActivationReadinessController {

    private final AuthenticatedPrincipalResolver principalResolver;
    private final AdrActivationReadinessService service;

    @GetMapping("/api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/readiness")
    public ResponseEntity<AdrActivationReadinessResponse> readiness(
            @PathVariable UUID projectId,
            @PathVariable UUID sourceId,
            HttpServletRequest request) {
        AuthenticatedPrincipal principal = principalResolver.resolve(request)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(service.check(principal, projectId, sourceId));
    }
}
