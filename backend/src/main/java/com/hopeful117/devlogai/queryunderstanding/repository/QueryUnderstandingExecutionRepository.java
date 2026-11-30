package com.hopeful117.devlogai.queryunderstanding.repository;

import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import jakarta.persistence.LockModeType;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.*;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface QueryUnderstandingExecutionRepository
        extends JpaRepository<QueryUnderstandingExecution, UUID> {
    Optional<QueryUnderstandingExecution> findByRequestDigest(String requestDigest);
    Optional<QueryUnderstandingExecution> findByIdempotencyKeyHashAndIdempotencyScopeHash(
            String keyHash, String scopeHash);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select execution from QueryUnderstandingExecution execution where execution.id = :id")
    Optional<QueryUnderstandingExecution> findForUpdate(@Param("id") UUID id);

    @Query(value = "with lock_result as materialized (select pg_advisory_xact_lock(hashtextextended(:lockKey, 0))) select 1 from lock_result", nativeQuery = true)
    Long acquireSubmissionLock(@Param("lockKey") String lockKey);

    @Query("""
        select execution from QueryUnderstandingExecution execution
        where execution.status in :statuses and execution.deadlineAt < :now
        order by execution.deadlineAt asc, execution.id asc
        """)
    List<QueryUnderstandingExecution> findExpired(
            @Param("statuses") List<QueryUnderstandingStatus> statuses,
            @Param("now") Instant now, Pageable pageable);
}
