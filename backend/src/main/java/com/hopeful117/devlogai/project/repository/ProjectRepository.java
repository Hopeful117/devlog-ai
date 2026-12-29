package com.hopeful117.devlogai.project.repository;

import com.hopeful117.devlogai.project.entity.Project;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface ProjectRepository extends JpaRepository<Project, UUID> {

    Optional<Project>findBySlug(String slug);
    boolean existsBySlug(String slug);
    boolean existsByNameAndIdNot(String name, UUID id);

    /** Projects opened to the configured agent in Core itself (ADR-096 D3), without the configured list. */
    @Query(value = "SELECT p.slug FROM projects p JOIN project_agent_access a ON a.project_id = p.id", nativeQuery = true)
    List<String> findSlugsOpenedToAgent();
}
