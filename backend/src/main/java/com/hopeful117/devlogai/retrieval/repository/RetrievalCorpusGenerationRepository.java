package com.hopeful117.devlogai.retrieval.repository;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration.Role;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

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
}
