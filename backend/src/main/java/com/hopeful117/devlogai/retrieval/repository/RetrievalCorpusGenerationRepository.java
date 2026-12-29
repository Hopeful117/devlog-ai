package com.hopeful117.devlogai.retrieval.repository;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration.Role;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Writers serialize on the scope's {@code project_source_freshness} row before reading a generation. */
@Repository
public interface RetrievalCorpusGenerationRepository extends JpaRepository<RetrievalCorpusGeneration, UUID> {

    Optional<RetrievalCorpusGeneration> findByProjectIdAndSourceRepositoryIdAndCorpusAndRole(
            UUID projectId, UUID sourceRepositoryId, DocumentCorpus corpus, Role role);

    /** The generation used by searches. */
    default Optional<RetrievalCorpusGeneration> findActive(
            UUID projectId, UUID sourceRepositoryId, DocumentCorpus corpus) {
        return findByProjectIdAndSourceRepositoryIdAndCorpusAndRole(
                projectId, sourceRepositoryId, corpus, Role.ACTIVE);
    }

    default Optional<RetrievalCorpusGeneration> findCandidate(
            UUID projectId, UUID sourceRepositoryId, DocumentCorpus corpus) {
        return findByProjectIdAndSourceRepositoryIdAndCorpusAndRole(
                projectId, sourceRepositoryId, corpus, Role.CANDIDATE);
    }

    /** Failed ADR candidates of followed sources (active, project not archived) whose automatic retry is due (Story 0319). */
    @Query("""
            select new com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository$DueRetry(
                       g.projectId, g.sourceRepositoryId, g.generationId)
              from RetrievalCorpusGeneration g, Source s
             where s.id = g.sourceRepositoryId and s.active = true
               and s.project.status <> com.hopeful117.devlogai.project.entity.ProjectStatus.ARCHIVED
               and g.corpus = com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR
               and g.role = com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration$Role.CANDIDATE
               and g.status = 'INCOMPLETE' and g.nextAttemptAt <= :now
             order by g.nextAttemptAt
            """)
    List<DueRetry> findDueRetries(@Param("now") Instant now);

    record DueRetry(UUID projectId, UUID sourceId, UUID generationId) {
    }
}
