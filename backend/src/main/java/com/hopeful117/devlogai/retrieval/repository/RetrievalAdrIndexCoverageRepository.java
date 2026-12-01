package com.hopeful117.devlogai.retrieval.repository;

import com.hopeful117.devlogai.retrieval.entity.RetrievalAdrIndexCoverage;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.util.Optional;
import java.util.UUID;

@Repository
public interface RetrievalAdrIndexCoverageRepository
        extends JpaRepository<RetrievalAdrIndexCoverage, RetrievalAdrIndexCoverage.Key> {

    Optional<RetrievalAdrIndexCoverage> findByProjectIdAndSourceRepositoryId(
            UUID projectId, UUID sourceRepositoryId);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("""
            select coverage from RetrievalAdrIndexCoverage coverage
            where coverage.projectId = :projectId
              and coverage.sourceRepositoryId = :sourceRepositoryId
            """)
    Optional<RetrievalAdrIndexCoverage> lockByScope(
            @Param("projectId") UUID projectId,
            @Param("sourceRepositoryId") UUID sourceRepositoryId);
}
