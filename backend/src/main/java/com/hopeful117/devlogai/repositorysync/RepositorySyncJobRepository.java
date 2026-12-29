package com.hopeful117.devlogai.repositorysync;

import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.source.entity.Source;
import org.springframework.data.jpa.repository.*;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Repository
public interface RepositorySyncJobRepository extends JpaRepository<RepositorySyncJob, UUID> {

    Optional<RepositorySyncJob> findTopByProjectIdAndSourceIdOrderByCreatedAtDesc(UUID projectId, UUID sourceId);

    /** First failure since the given revision, empty for none, became the ingested one (Story 0319). */
    @Query("""
            select min(j.completedAt) from RepositorySyncJob j
             where j.source.id = :sourceId and coalesce(j.fromRevision, '') = :fromRevision
               and j.status = com.hopeful117.devlogai.repositorysync.RepositorySyncJob$SyncStatus.FAILED
            """)
    Instant findFailingSince(@Param("sourceId") UUID sourceId, @Param("fromRevision") String fromRevision);

    List<RepositorySyncJob> findByProjectIdAndSourceId(UUID projectId, UUID sourceId);

    List<RepositorySyncJob> findByProjectIdAndSourceIdAndStatus(UUID projectId, UUID sourceId, RepositorySyncJob.SyncStatus status);

    boolean existsBySourceIdAndStatusIn(UUID sourceId, List<RepositorySyncJob.SyncStatus> statuses);

    List<RepositorySyncJob> findByStatusOrderByCreatedAtAsc(RepositorySyncJob.SyncStatus status);

    List<RepositorySyncJob> findByStatus(RepositorySyncJob.SyncStatus status);

    long countByProjectIdAndSourceIdAndStatus(UUID projectId, UUID sourceId, RepositorySyncJob.SyncStatus status);
}