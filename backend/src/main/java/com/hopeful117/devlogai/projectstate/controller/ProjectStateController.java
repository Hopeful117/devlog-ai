package com.hopeful117.devlogai.projectstate.controller;

import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.projectstate.dto.response.ProjectStateResponse;
import com.hopeful117.devlogai.projectstate.service.ProjectStateProjectionService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/projects")
@RequiredArgsConstructor
public class ProjectStateController {

    private final ProjectStateProjectionService projectionService;
    private final AuthenticatedPrincipalResolver principalResolver;
    private final CoreProjectAuthorizationService authorization;

    @GetMapping("/{projectId}/state")
    public ProjectStateResponse getProjectState(
            @PathVariable UUID projectId,
            HttpServletRequest httpRequest
    ) {
        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        // The state lists the project's pending proposals.
        if (!authorization.canReadProposals(principal, projectId)) {
            throw new EntityNotFoundException("Project", projectId);
        }
        return projectionService.getProjectState(projectId);
    }
}
