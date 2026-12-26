package com.hopeful117.devlogai.retrieval.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrActivationReadinessService;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusResponse;
import com.hopeful117.devlogai.retrieval.activation.AdrIndexingStatusService;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingAdminService;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingScheduleResponse;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/**
 * Story 0313: readiness, explicit start and status of the Engineering Story index. Separate from
 * the ADR endpoints so that an access or an approval given for ADRs never covers Stories. Only the
 * start can lead to provider calls, and it is refused while Story indexing is disabled.
 */
@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/projects/{projectId}/sources/{sourceId}/retrieval/stories")
public class StoryIndexingController {

    private static final DocumentCorpus CORPUS = DocumentCorpus.ENGINEERING_STORY;

    private final AuthenticatedPrincipalResolver principalResolver;
    private final AdrActivationReadinessService readinessService;
    private final AdrIndexingStatusService statusService;
    private final AdrIndexingAdminService adminService;

    @GetMapping("/readiness")
    public ResponseEntity<AdrActivationReadinessResponse> readiness(
            @PathVariable UUID projectId, @PathVariable UUID sourceId, HttpServletRequest request) {
        return ResponseEntity.ok(readinessService.check(CORPUS, principal(request), projectId, sourceId));
    }

    @GetMapping("/status")
    public ResponseEntity<AdrIndexingStatusResponse> status(
            @PathVariable UUID projectId, @PathVariable UUID sourceId, HttpServletRequest request) {
        return ResponseEntity.ok(statusService.status(CORPUS, principal(request), projectId, sourceId));
    }

    @PostMapping("/backfill")
    public ResponseEntity<AdrIndexingScheduleResponse> start(
            @PathVariable UUID projectId, @PathVariable UUID sourceId, HttpServletRequest request) {
        return ResponseEntity.accepted().body(
                adminService.schedule(CORPUS, principal(request), projectId, sourceId));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
