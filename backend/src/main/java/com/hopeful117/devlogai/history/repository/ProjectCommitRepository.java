package com.hopeful117.devlogai.history.repository;

import com.hopeful117.devlogai.history.entity.ProjectCommit;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface ProjectCommitRepository extends JpaRepository<ProjectCommit, UUID> {
    boolean existsBySourceIdAndCommitHash(UUID sourceId, String commitHash);

    /** Serializes the existence check and insert of one source until the current transaction ends. */
    @Query(value = "with lock_result as materialized (select pg_advisory_xact_lock(hashtextextended(:lockKey, 0))) select 1 from lock_result", nativeQuery = true)
    Long acquireImportLock(@Param("lockKey") String lockKey);

    /** The lock shared by every import of a source and by its checkpoint update. */
    default void lockImport(UUID sourceId) {
        acquireImportLock("history-import:" + sourceId);
    }

    /** Whether a stored commit is reachable from another one through the stored parents of a source. */
    @Query(value = """
            with recursive reachable(hash) as (
                select cast(:descendant as text)
                union
                select cast(p.parent_hash as text)
                from reachable r
                join project_commits c on c.commit_hash = r.hash and c.source_id = :sourceId
                join commit_parents p on p.project_commit_id = c.id
            )
            select exists(select 1 from reachable where hash = :ancestor)
            """, nativeQuery = true)
    boolean isStoredAncestor(@Param("sourceId") UUID sourceId, @Param("ancestor") String ancestor,
                             @Param("descendant") String descendant);

    @EntityGraph(attributePaths = {"source", "parents"})
    Optional<ProjectCommit> findBySourceIdAndCommitHash(UUID sourceId, String commitHash);

    @EntityGraph(attributePaths = {"source", "changedFiles"})
    Optional<ProjectCommit> findWithChangedFilesBySourceIdAndCommitHash(UUID sourceId, String commitHash);

    List<ProjectCommit> findByProjectIdOrderByCommittedAtAscCommitHashAsc(UUID projectId);

    @EntityGraph(attributePaths = {"project", "source", "parents"})
    List<ProjectCommit> findWithParentsByProjectIdOrderByCommittedAtAscCommitHashAsc(UUID projectId);

    @EntityGraph(attributePaths = {"project", "source", "changedFiles"})
    List<ProjectCommit> findWithChangedFilesByProjectIdOrderByCommittedAtAscCommitHashAsc(UUID projectId);

    @EntityGraph(attributePaths = {"parents", "source"})
    List<ProjectCommit> findByProjectIdOrderByCommittedAtDescCommitHashDesc(
            UUID projectId, Pageable pageable);

    @EntityGraph(attributePaths = {"source", "changedFiles"})
    @Query("select c from ProjectCommit c where c.project.id = :projectId "
            + "order by c.committedAt desc, c.commitHash desc")
    List<ProjectCommit> findRecentWithChangedFiles(@Param("projectId") UUID projectId,
            Pageable pageable);

    @EntityGraph(attributePaths = {"changedFiles"})
    List<ProjectCommit> findByProjectIdAndCommittedAtAfterOrderByCommittedAtDescCommitHashDesc(
            UUID projectId, java.time.Instant after);

    Optional<ProjectCommit> findTopBySourceIdOrderByCommittedAtDescCommitHashDesc(
            UUID sourceId);
}
