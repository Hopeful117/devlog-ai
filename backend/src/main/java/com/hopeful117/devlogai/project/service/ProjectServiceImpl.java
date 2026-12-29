package com.hopeful117.devlogai.project.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.ProjectMembership;
import com.hopeful117.devlogai.authorization.ProjectOwnershipGrantRecorder;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.authorization.UnauthenticatedPrincipalException;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.dto.request.UpdateProjectRequest;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.project.exception.ProjectSlugAlreadyExistsException;
import com.hopeful117.devlogai.project.mapper.ProjectMapper;
import com.hopeful117.devlogai.project.repository.ProjectOwnerGrantRepository;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.projectadministration.ProjectAdministrationService;
import com.hopeful117.devlogai.projectadministration.ProjectOperation;
import com.hopeful117.devlogai.provisioning.OwnerlessProjectProvisioningPermit;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import com.hopeful117.devlogai.shared.service.SlugService;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.Objects;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class ProjectServiceImpl implements ProjectService{

    private static final String PROJECT_ENTITY = "Project";

    private final ProjectRepository projectRepository;
    private final ProjectMapper projectMapper;
    private final SlugService slugService;
    private final ProjectOwnerGrantRepository ownerGrants;
    private final ProjectOwnershipGrantRecorder grantRecorder;
    private final com.hopeful117.devlogai.authorization.ProjectMembershipRepository memberships;
    private final CoreProjectAuthorizationService authorization;
    private final ProjectAdministrationService administration;

    @Override
    @Transactional
    public ProjectResponse create(
            CreateProjectRequest request, AuthenticatedPrincipal principal, String initialOwnerPrincipalId) {
       requireHumanPrincipal(principal);
       if (initialOwnerPrincipalId == null || !initialOwnerPrincipalId.equals(principal.principalId())) {
           throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Eligible human ownership is required.");
       }
       return createProject(request, initialOwnerPrincipalId);
    }

    @Override
    @Transactional
    public ProjectResponse createOwnerlessForProvisioning(
            CreateProjectRequest request, OwnerlessProjectProvisioningPermit permit) {
       Objects.requireNonNull(permit, "Ownerless provisioning capability is required");
       return createProject(request, null);
    }

    private ProjectResponse createProject(CreateProjectRequest request, String initialOwnerPrincipalId) {
       String slug = slugService.generate(request.getName());
        if(projectRepository.existsBySlug(slug)){
            throw new ProjectSlugAlreadyExistsException(slug);
        }
        Project project = projectMapper.toEntity(request);
        project.setSlug(slug);
        project.setStatus(ProjectStatus.ACTIVE);
        project=projectRepository.save(project);
        if (initialOwnerPrincipalId != null) {
            ProjectMembership owner = ownerGrants.saveAndFlush(ProjectMembership.builder()
                    .principalId(initialOwnerPrincipalId)
                    .project(project)
                    .role(ProjectRole.PROJECT_OWNER)
                    .build());
            UUID operation = UUID.randomUUID();
            grantRecorder.recordGrant(operation, "CREATION", initialOwnerPrincipalId,
                    initialOwnerPrincipalId, "HUMAN_CREATOR", null);
            grantRecorder.recordChange(operation, project.getId(), owner.getId(), "INSERTED", null);
            return toResponse(project, ProjectRole.PROJECT_OWNER);
        }
        return projectMapper.toResponse(project);
    }

    @Override
    @Transactional(readOnly = true)
    public ProjectResponse getBySlugForCoreAuthorization(String slug) {
        Project project = projectRepository.findBySlug(slug)
                .orElseThrow(() -> new EntityNotFoundException(PROJECT_ENTITY, slug));
        return projectMapper.toResponse(project);
    }

    @Override
    @Transactional(readOnly = true)
    public ProjectResponse getBySlug(String slug, AuthenticatedPrincipal principal) {
        requireHumanPrincipal(principal);
        Project project = projectRepository.findBySlug(slug)
                .orElseThrow(() ->
                        new EntityNotFoundException(PROJECT_ENTITY, slug)
                );

        if (!authorization.hasHumanProjectReadAccess(principal, project)) {
            throw notFound(slug);
        }
        return toResponse(project, authorization.isHumanProjectOwner(principal, project)
                ? ProjectRole.PROJECT_OWNER : ProjectRole.PROJECT_READER);
    }

    @Override
    @Transactional(readOnly = true)
    public List<ProjectResponse> getAll(AuthenticatedPrincipal principal) {
        requireHumanPrincipal(principal);
        return memberships.findAllByPrincipalIdAndRoleIn(
                        principal.principalId(),
                        List.of(ProjectRole.PROJECT_READER, ProjectRole.PROJECT_OWNER))
                .stream()
                .map(membership -> toResponse(membership.getProject(), membership.getRole()))
                .toList();
    }

    @Override
    @Transactional
    public ProjectResponse update(String slug, UpdateProjectRequest request, AuthenticatedPrincipal principal) {
        requireHumanPrincipal(principal);
        Project project = projectRepository.findBySlug(slug)
                .orElseThrow(() ->
                        new EntityNotFoundException(PROJECT_ENTITY, slug)
                );

        requireOwner(principal, project, slug);

        if (request.getName() != null) {
            String normalizedName = request.getName().trim();
            if (projectRepository.existsByNameAndIdNot(normalizedName, project.getId())) {
                throw duplicateName(normalizedName);
            }
            request.setName(normalizedName);
        }

        projectMapper.updateProject(request, project);

        try {
            project = projectRepository.saveAndFlush(project);
        } catch (DataIntegrityViolationException exception) {
            if (request.getName() != null && violatesProjectNameConstraint(exception)) {
                throw duplicateName(request.getName());
            }
            throw exception;
        }

        return toResponse(project, ProjectRole.PROJECT_OWNER);
    }

    @Override
    @Transactional
    public void archive(String slug, AuthenticatedPrincipal principal) {
        requireHumanPrincipal(principal);
        Project project = projectRepository.findBySlug(slug)
                .orElseThrow(() ->
                        new EntityNotFoundException(PROJECT_ENTITY, slug)
                );

        requireOwner(principal, project, slug);
        administration.applyForOwner(ProjectOperation.ARCHIVE, slug, null, principal.principalId());
    }

    @Override
    @Transactional
    public void delete(String slug, AuthenticatedPrincipal principal) {
        requireHumanPrincipal(principal);
        Project project = projectRepository.findBySlug(slug)
                .orElseThrow(() -> new EntityNotFoundException(PROJECT_ENTITY, slug));

        requireOwner(principal, project, slug);
        administration.applyForOwner(ProjectOperation.DELETE, slug, null, principal.principalId());
    }

    private ProjectResponse toResponse(Project project, ProjectRole callerRole) {
        ProjectResponse response = projectMapper.toResponse(project);
        response.setRole(callerRole);
        return response;
    }

    private void requireHumanPrincipal(AuthenticatedPrincipal principal) {
        if (principal == null) {
            throw new UnauthenticatedPrincipalException();
        }
        if (!authorization.isHumanCrudPrincipal(principal)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Human project authority is required.");
        }
    }

    private void requireOwner(AuthenticatedPrincipal principal, Project project, String slug) {
        if (!authorization.isHumanProjectOwner(principal, project)) {
            throw notFound(slug);
        }
    }

    private EntityNotFoundException notFound(String slug) {
        return new EntityNotFoundException(PROJECT_ENTITY, slug);
    }

    private ConflictException duplicateName(String name) {
        return new ConflictException("A project named '%s' already exists".formatted(name));
    }

    private boolean violatesProjectNameConstraint(Throwable failure) {
        Throwable current = failure;
        while (current != null) {
            String message = current.getMessage();
            if (message != null && (message.contains("projects_name_key")
                    || message.contains("uk_projects_name"))) {
                return true;
            }
            current = current.getCause();
        }
        return false;
    }
}
