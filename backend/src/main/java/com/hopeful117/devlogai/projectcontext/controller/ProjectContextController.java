package com.hopeful117.devlogai.projectcontext.controller;

import java.util.UUID;

import com.hopeful117.devlogai.contracts.projectcontext.ProjectContext;
import com.hopeful117.devlogai.project.service.ProjectService;
import com.hopeful117.devlogai.projectcontext.ProjectContextProvider;
import com.hopeful117.devlogai.projectcontext.ProjectContextSnapshot;
import com.hopeful117.devlogai.projectcontext.mapper.ProjectContextContractMapper;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;



@RestController
@RequestMapping("/api/v1/projects")
@RequiredArgsConstructor
public class ProjectContextController {

    private final ProjectContextProvider projectContextProvider;
    private final ProjectContextContractMapper mapper;
    private final ProjectService projectService;
    private final AuthenticatedPrincipalResolver principalResolver;
    private final CoreProjectAuthorizationService authorizationService;

    @GetMapping("/{projectSlug}/context")
    public ResponseEntity<ProjectContext> getProjectContext(
            @PathVariable String projectSlug,
            HttpServletRequest servletRequest
    ) {
        var principal = principalResolver.resolve(servletRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        UUID projectId = projectService.getBySlugForCoreAuthorization(projectSlug).getId();
        if (!authorizationService.isAuthorized(principal, projectId, "MCP_ENGINEERING_CONTEXT_READ")) {
            throw new EntityNotFoundException("Project", projectSlug);
        }
        ProjectContextSnapshot snapshot = projectContextProvider.build(projectId);
        ProjectContext context = mapper.toContract(snapshot);

        return ResponseEntity.ok(context);
    }
}
