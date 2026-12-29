package com.hopeful117.devlogai.retrieval.repository;

import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@Repository
public interface RetrievalIndexingQueueRepository extends JpaRepository<RetrievalIndexingQueueEntry, UUID> {

    List<RetrievalIndexingQueueEntry> findTop10ByStatusOrderByQueuedAtAsc(String status);

    interface StatusCount {
        String getStatus();
        long getCount();
    }

    /** Story 0270 A3: queue totals of one ADR generation, for agent-drivable monitoring. */
    @Query(value = """
            SELECT status AS status, count(*) AS count
              FROM retrieval_indexing_queue
             WHERE generation_id = :generationId
             GROUP BY status
             ORDER BY status
            """, nativeQuery = true)
    List<StatusCount> countByGeneration(@Param("generationId") UUID generationId);

    /** Why a generation waits: quota suspended or provider not configured (Story 0319). */
    @Query(value = """
            SELECT last_error FROM retrieval_indexing_queue
             WHERE generation_id = :generationId AND status = 'PENDING'
               AND last_error IN ('EMBEDDING_QUOTA_SUSPENDED', 'EMBEDDING_PROVIDER_NOT_CONFIGURED')
             ORDER BY last_error DESC LIMIT 1
            """, nativeQuery = true)
    java.util.Optional<String> findWaitingReason(@Param("generationId") UUID generationId);

    /** Pending jobs of every type except the given ones, in queue order. */
    List<RetrievalIndexingQueueEntry> findTop10ByStatusAndSourceTypeNotInOrderByQueuedAtAsc(
            String status, java.util.Collection<String> sourceTypes);

    /** Jobs of a superseded generation would only take queue slots. */
    @Modifying
    @Transactional
    @Query(value = """
            UPDATE retrieval_indexing_queue
               SET status = 'STALE', last_error = 'Generation was superseded'
             WHERE generation_id = :generationId AND status = 'PENDING'
            """, nativeQuery = true)
    int markPendingStale(@Param("generationId") UUID generationId);

    /** Story 0270 A2-D3: pending selection restricted to given source types (ADR-only when gated). */
    List<RetrievalIndexingQueueEntry> findTop10ByStatusAndSourceTypeInOrderByQueuedAtAsc(
            String status, java.util.Collection<String> sourceTypes);

    @Modifying
    @Transactional
    @Query(value = """
            UPDATE retrieval_indexing_queue
               SET status = 'PROCESSING', claimed_at = :claimedAt
             WHERE id = :id AND status = 'PENDING'
            """, nativeQuery = true)
    int claimPending(@Param("id") UUID id, @Param("claimedAt") Instant claimedAt);

    @Modifying
    @Transactional
    @Query(value = """
            UPDATE retrieval_indexing_queue
               SET status = 'PENDING', claimed_at = NULL
             WHERE status = 'PROCESSING' AND claimed_at < :expiredBefore
            """, nativeQuery = true)
    int releaseExpiredClaims(@Param("expiredBefore") Instant expiredBefore);

    long countByGenerationIdAndSourceTypeAndStatus(
            UUID generationId, String sourceType, String status);

    List<RetrievalIndexingQueueEntry> findByGenerationIdAndSourceType(
            UUID generationId, String sourceType);
}
