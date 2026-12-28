package com.hopeful117.devlogai.history.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import com.hopeful117.devlogai.contracts.projecthistory.ProjectHistorySearchResult;
import com.hopeful117.devlogai.history.context.CommitDiffAnalysisContext;
import com.hopeful117.devlogai.repositorysync.ExplicitHistoryImportResponse;
import com.hopeful117.devlogai.repositorysync.ExplicitHistoryImportService;
import com.hopeful117.devlogai.history.dto.ProjectCommitResponse;
import com.hopeful117.devlogai.history.service.ProjectHistorySearchService;
import com.hopeful117.devlogai.history.service.ProjectHistoryService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/project-history")
public class ProjectHistoryController {
    private final ProjectHistoryService historyService;
    private final ExplicitHistoryImportService importService;
    private final ProjectHistorySearchService searchService;
    private final SourceRepository sources;
    private final ProjectRouteAccess access;

    public ProjectHistoryController(
            ProjectHistoryService historyService,
            ExplicitHistoryImportService importService,
            ProjectHistorySearchService searchService,
            SourceRepository sources,
            ProjectRouteAccess access
    ) {
        this.historyService = historyService;
        this.importService = importService;
        this.searchService = searchService;
        this.sources = sources;
        this.access = access;
    }

    @PostMapping("/repositories/{repositoryId}/imports")
    public ResponseEntity<ExplicitHistoryImportResponse> importHistory(
            @PathVariable UUID repositoryId,
            @RequestParam(required = false) String revision,
            HttpServletRequest httpRequest
    ) {
        access.requireOwnerOrAgent(httpRequest, () -> sources.findWithProjectById(repositoryId)
                .orElseThrow(() -> new EntityNotFoundException("Source", repositoryId))
                .getProject().getId(), "Source", repositoryId);
        return ResponseEntity.ok(importService.importHistory(repositoryId, revision));
    }

    @GetMapping("/projects/{projectId}/commits")
    public ResponseEntity<List<ProjectCommitResponse>> getProjectHistory(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest
    ) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(historyService.getProjectHistory(projectId));
    }

    @GetMapping("/repositories/{repositoryId}/commits/{commitHash}/context")
    public ResponseEntity<CommitDiffAnalysisContext> getCommitContext(
            @PathVariable UUID repositoryId,
            @PathVariable String commitHash,
            HttpServletRequest httpRequest
    ) {
        boolean readable = sources.findWithProjectById(repositoryId)
                .filter(source -> access.canRead(httpRequest, source.getProject().getId())).isPresent();
        if (!readable) {
            throw new EntityNotFoundException("ProjectCommit", commitHash);
        }
        return ResponseEntity.ok(historyService.getCommitContext(repositoryId, commitHash));
    }

    @GetMapping("/projects/{projectId}/commits/search")
    public ResponseEntity<ProjectHistorySearchResult> searchHistory(
            @PathVariable UUID projectId,
            @RequestParam String query,
            @RequestParam(required = false) Integer limit,
            HttpServletRequest httpRequest
    ) {
        access.requireRead(httpRequest, projectId, "Project", projectId);
        return ResponseEntity.ok(searchService.search(projectId, query, limit));
    }
}
