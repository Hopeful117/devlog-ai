package com.hopeful117.devlogai.projectadministration;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** Used by the DevLog MCP server only: preview, dialog in the client, then submission (ADR-095). */
@RestController
@RequestMapping("/api/v1/project-administration")
@RequiredArgsConstructor
public class ProjectAdministrationController {
    private final ClientProjectAdministrationService service;
    private final AuthenticatedPrincipalResolver principalResolver;

    @GetMapping("/projects")
    public List<ProjectOverview> list(HttpServletRequest httpRequest) {
        return service.list(principal(httpRequest));
    }

    @PostMapping("/preview")
    public ProjectOperationPlan preview(@Valid @RequestBody ClientProjectOperationRequest request,
                                        HttpServletRequest httpRequest) {
        return service.preview(request, principal(httpRequest));
    }

    @PostMapping("/operations")
    public ProjectOperationResult submit(@Valid @RequestBody ClientProjectOperationRequest request,
                                         HttpServletRequest httpRequest) {
        return service.submit(request, principal(httpRequest));
    }

    @PostMapping("/creations/preview")
    public ProjectCreationPlan previewCreation(@Valid @RequestBody ClientProjectCreationRequest request,
                                               HttpServletRequest httpRequest) {
        return service.previewCreation(request, principal(httpRequest));
    }

    @PostMapping("/creations")
    public ProjectCreationResult create(@Valid @RequestBody ClientProjectCreationRequest request,
                                        HttpServletRequest httpRequest) {
        return service.create(request, principal(httpRequest));
    }

    private AuthenticatedPrincipal principal(HttpServletRequest request) {
        return principalResolver.resolve(request).orElseThrow(UnauthenticatedPrincipalException::new);
    }
}
