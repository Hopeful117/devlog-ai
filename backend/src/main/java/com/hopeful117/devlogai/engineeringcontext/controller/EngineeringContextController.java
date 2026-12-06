package com.hopeful117.devlogai.engineeringcontext.controller;

import com.hopeful117.devlogai.contracts.engineeringcontext.EngineeringContext;
import com.hopeful117.devlogai.contracts.engineeringcontext.DocumentaryEngineeringContext;
import com.hopeful117.devlogai.engineeringcontext.EngineeringContextFacade;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/projects")
public class EngineeringContextController {
    private final EngineeringContextFacade engineeringContextFacade;
    private final AuthenticatedPrincipalResolver principalResolver;
    private final ProjectRepository projectRepository;
    private final CoreProjectAuthorizationService authorizationService;

    public EngineeringContextController(EngineeringContextFacade engineeringContextFacade) {
        this(engineeringContextFacade, null, null, null);
    }

    @GetMapping(DocumentaryEngineeringContext.PROJECT_ROUTE)
    public DocumentaryEngineeringContext getDocumentaryContext(
            @PathVariable String projectSlug,
            @RequestParam String executionMode,
            @RequestParam String intent,
            @RequestParam(required = false) List<String> files,
            @RequestParam(required = false) UUID storyId,
            @RequestParam(required = false) String question,
            @RequestParam(required = false) String revision,
            HttpServletRequest servletRequest
    ) {
        if (!DocumentaryEngineeringContext.MODE.equals(executionMode)) {
            throw new org.springframework.web.server.ResponseStatusException(
                    org.springframework.http.HttpStatus.BAD_REQUEST, "Unsupported documentary execution mode");
        }
        String effectiveQuestion = blankToNull(question);
        String effectiveRevision = blankToNull(revision);
        validate(effectiveQuestion, effectiveRevision);
        authorize(projectSlug, servletRequest);
        return engineeringContextFacade.getDocumentaryContext(projectSlug, intent,
                files == null ? List.of() : files, storyId, effectiveQuestion, effectiveRevision);
    }

    @Autowired
    public EngineeringContextController(
            EngineeringContextFacade engineeringContextFacade,
            AuthenticatedPrincipalResolver principalResolver,
            ProjectRepository projectRepository,
            CoreProjectAuthorizationService authorizationService) {
        this.engineeringContextFacade = engineeringContextFacade;
        this.principalResolver = principalResolver;
        this.projectRepository = projectRepository;
        this.authorizationService = authorizationService;
    }

    @GetMapping("/{projectSlug}/engineering-context")
    public ResponseEntity<EngineeringContext> getEngineeringContext(
            @PathVariable String projectSlug,
            @RequestParam String intent,
            @RequestParam(required = false) List<String> files,
            @RequestParam(required = false) UUID storyId,
            @RequestParam(required = false) String question,
            @RequestParam(required = false) String revision,
            HttpServletRequest servletRequest
    ) {
        String effectiveQuestion = blankToNull(question);
        String effectiveRevision = blankToNull(revision);
        validate(effectiveQuestion, effectiveRevision);
        if (servletRequest.getParameter("executionMode") != null) {
            throw new org.springframework.web.server.ResponseStatusException(
                    org.springframework.http.HttpStatus.BAD_REQUEST, "Use the documentary-v1 route for strict lookup");
        }
        authorize(projectSlug, servletRequest);
        // Convert null files to empty list for consistent behavior
        List<String> effectiveFiles = files != null ? files : List.of();
        if (effectiveQuestion != null || effectiveRevision != null) {
            // Story 0271 D4: question-driven and/or revision-pinned context through the same
            // canonical Core path as the Story Agent; the contract type is unchanged.
            return ResponseEntity.ok(engineeringContextFacade.getCanonicalEngineeringContext(
                    projectSlug, intent, effectiveFiles, storyId, effectiveQuestion, effectiveRevision)
                    .projection());
        }
        return ResponseEntity.ok(
                engineeringContextFacade.getEngineeringContext(
                        projectSlug,
                        intent,
                        effectiveFiles,
                        storyId
                )
        );
    }

    private void authorize(String projectSlug, HttpServletRequest servletRequest) {
        if (principalResolver == null) return;
        var principal = principalResolver.resolve(servletRequest).orElseThrow(UnauthenticatedPrincipalException::new);
        var project = projectRepository.findBySlug(projectSlug)
                .orElseThrow(() -> new com.hopeful117.devlogai.shared.exception.EntityNotFoundException(
                        "Project", projectSlug));
        if (!authorizationService.isAuthorized(principal, project, "MCP_ENGINEERING_CONTEXT_READ")) {
            throw new com.hopeful117.devlogai.shared.exception.EntityNotFoundException("Project", projectSlug);
        }
    }

    private static final int MAX_QUESTION_LENGTH = 2000;
    private static final java.util.regex.Pattern COMMIT_SHA =
            java.util.regex.Pattern.compile("[0-9a-fA-F]{40}|[0-9a-fA-F]{64}");

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.strip();
    }

    private static void validate(String question, String revision) {
        if (question != null && question.length() > MAX_QUESTION_LENGTH) {
            throw new org.springframework.web.server.ResponseStatusException(
                    org.springframework.http.HttpStatus.BAD_REQUEST,
                    "question must not exceed " + MAX_QUESTION_LENGTH + " characters");
        }
        if (revision != null && !COMMIT_SHA.matcher(revision).matches()) {
            throw new org.springframework.web.server.ResponseStatusException(
                    org.springframework.http.HttpStatus.BAD_REQUEST,
                    "revision must be a full 40- or 64-character commit SHA");
        }
    }
}
