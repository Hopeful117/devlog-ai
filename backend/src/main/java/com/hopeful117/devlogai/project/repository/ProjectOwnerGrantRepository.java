package com.hopeful117.devlogai.project.repository;

import com.hopeful117.devlogai.authorization.ProjectMembership;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.UUID;

/**
 * Persists the initial owner membership written atomically with a project. Lives beside
 * {@link ProjectRepository} so the isolated first-project context scans no other package.
 */
public interface ProjectOwnerGrantRepository extends JpaRepository<ProjectMembership, UUID> {
}
