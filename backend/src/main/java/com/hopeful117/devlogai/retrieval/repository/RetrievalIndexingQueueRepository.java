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
