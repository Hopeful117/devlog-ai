package com.hopeful117.devlogai.project.service;

import com.hopeful117.devlogai.project.dto.request.CreateProjectRequest;
import com.hopeful117.devlogai.project.dto.request.UpdateProjectRequest;
import com.hopeful117.devlogai.project.dto.response.ProjectResponse;

import java.util.List;

public interface ProjectService {
   /** Creates a project with no membership (ownerless). */
   default ProjectResponse create(CreateProjectRequest request) {
      return create(request, null);
   }

   /**
    * Creates a project. When {@code initialOwnerPrincipalId} is non-null the project and its
    * PROJECT_OWNER membership and receipt commit together or not at all.
    */
   ProjectResponse create(CreateProjectRequest request, String initialOwnerPrincipalId);

   ProjectResponse getBySlug(String slug);

   List<ProjectResponse> getAll();

   ProjectResponse update(String slug, UpdateProjectRequest request);

   void archive(String slug);

   void delete(String slug);

}
