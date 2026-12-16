package com.hopeful117.devlogai.project.service;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.dto.request.UpdateProjectRequest;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;
import com.hopeful117.devlogai.provisioning.OwnerlessProjectProvisioningPermit;

import java.util.List;

public interface ProjectService {
   /** Human API creation: owner membership and V108 receipt commit with the project. */
   ProjectResponse create(
           CreateProjectRequest request, AuthenticatedPrincipal principal, String initialOwnerPrincipalId);

   /** Internal provisioning path; requires a package-issued capability and an enclosing setup transaction. */
   ProjectResponse createOwnerlessForProvisioning(
           CreateProjectRequest request, OwnerlessProjectProvisioningPermit permit);

   ProjectResponse getBySlug(String slug, AuthenticatedPrincipal principal);

   /** Internal lookup for a caller that performs a Core-owned authorization check before disclosure. */
   ProjectResponse getBySlugForCoreAuthorization(String slug);

   List<ProjectResponse> getAll(AuthenticatedPrincipal principal);

   ProjectResponse update(String slug, UpdateProjectRequest request, AuthenticatedPrincipal principal);

   void archive(String slug, AuthenticatedPrincipal principal);

   void delete(String slug, AuthenticatedPrincipal principal);

}
