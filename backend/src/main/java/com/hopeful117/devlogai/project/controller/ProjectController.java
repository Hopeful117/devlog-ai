package com.hopeful117.devlogai.project.controller;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipalResolver;
import com.hopeful117.devlogai.authorization.ProjectOwnershipEligibility;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.dto.request.UpdateProjectRequest;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.project.service.ProjectService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.Authentication;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.net.URI;
import java.util.List;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/projects")
public class ProjectController {
    private final ProjectService projectService;
    private final AuthenticatedPrincipalResolver principalResolver;

    @PostMapping
    public ResponseEntity<ProjectResponse> create(
            @Valid @RequestBody CreateProjectRequest request,
            Authentication authentication,
            HttpServletRequest httpRequest) {

        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        String initialOwner = ProjectOwnershipEligibility.initialOwner(
                        principal,
                        authentication instanceof JwtAuthenticationToken jwtAuthentication
                                ? jwtAuthentication.getToken() : null)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.FORBIDDEN, "Only an eligible human caller may create a project."));
        ProjectResponse response = projectService.create(request, principal, initialOwner);

        URI location = URI.create("/api/v1/projects/" + response.getSlug());

        return ResponseEntity
                .created(location)
                .body(response);
    }

    @GetMapping
    public ResponseEntity <List<ProjectResponse>> getAll(HttpServletRequest httpRequest) {
        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(projectService.getAll(principal));
    }

    @GetMapping("/{slug}")
    public ResponseEntity<ProjectResponse> getBySlug(
            @PathVariable String slug, HttpServletRequest httpRequest) {

        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(projectService.getBySlug(slug, principal));
    }

    @PutMapping("/{slug}")
    public ResponseEntity<ProjectResponse> update(
            @PathVariable String slug,
            @Valid @RequestBody UpdateProjectRequest request, HttpServletRequest httpRequest) {

        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        return ResponseEntity.ok(
                projectService.update(slug, request, principal)
        );
    }

    @PatchMapping("/{slug}/archive")
    public ResponseEntity<Void> archive(
            @PathVariable String slug, HttpServletRequest httpRequest) {

        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        projectService.archive(slug, principal);

        return ResponseEntity.noContent().build();
    }

    @DeleteMapping("/{slug}")
    public ResponseEntity<Void> delete(@PathVariable String slug, HttpServletRequest httpRequest) {
        var principal = principalResolver.resolve(httpRequest)
                .orElseThrow(UnauthenticatedPrincipalException::new);
        projectService.delete(slug, principal);
        return ResponseEntity.noContent().build();
    }
}
