package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingScheduleResponse;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

@RestController
@RequiredArgsConstructor
public class AdrIndexingAdminController {

    private final AuthenticatedPrincipalResolver principalResolver;
    private final AdrIndexingAdminService service;

    @PostMapping("/api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/backfill")
    public ResponseEntity<AdrIndexingScheduleResponse> schedule(
            @PathVariable UUID projectId,
            @PathVariable UUID sourceId,
            HttpServletRequest request) {
        AuthenticatedPrincipal principal = principalResolver.resolve(request)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.accepted().body(service.schedule(principal, projectId, sourceId));
    }
}
