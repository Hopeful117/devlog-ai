package com.hopeful117.devlogai.source.repository;

import com.hopeful117.devlogai.source.entity.Source;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface SourceRepository extends JpaRepository<Source, UUID> {

    List<Source> findByProjectIdOrderByCreatedAtDescIdDesc(UUID projectId);

    List<Source> findByProjectIdAndActiveTrueOrderByCreatedAtDescIdDesc(UUID projectId);

    List<Source> findByProjectIdAndActiveTrueOrderByCreatedAtAscIdAsc(UUID projectId);

    Optional<Source> findByIdAndProject_IdAndActiveTrue(UUID id, UUID projectId);

    /** The sources DevLog follows: active, on a project that is not archived (ADR-095 D5). */
    @Query("""
            select s from Source s join fetch s.project p
             where s.type = :type and s.active = true
               and p.status <> com.hopeful117.devlogai.project.entity.ProjectStatus.ARCHIVED
             order by p.id, s.createdAt, s.id
            """)
    List<Source> findFollowedByType(@Param("type") com.hopeful117.devlogai.source.entity.SourceType type);

    @EntityGraph(attributePaths = {"project"})
    Optional<Source> findWithProjectById(UUID id);
}
