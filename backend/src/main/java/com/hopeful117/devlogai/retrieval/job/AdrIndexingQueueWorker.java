package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.chunking.ChunkedAdrIndexingService;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.AdrRepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

@Component
@RequiredArgsConstructor
public class AdrIndexingQueueWorker {

    private final AdrRepositoryDocumentInventory inventory;
    private final AdrIndexingRunService runService;
    private final ChunkedAdrIndexingService chunkedIndexingService;

    public void processInventory(RetrievalIndexingQueueEntry job) {
        var result = inventory.inventory(corpus(job),
                job.getProjectId(), job.getSourceRepositoryId(), job.getTargetRevision());
        boolean accepted = runService.acceptInventory(job.getProjectId(), job.getSourceRepositoryId(),
                job.getTargetRevision(), job.getGenerationId(), result, job);
        if (accepted && result.documents().isEmpty()) {
            runService.finalizeCoverage(job.getProjectId(), job.getSourceRepositoryId(), job.getGenerationId());
        }
    }

    /** Story 0269: a corpus document is indexed as deterministic chunks, one embedding call per chunk. */
    public IndexingResult processDocument(RetrievalIndexingQueueEntry job) {
        DocumentCorpus corpus = corpus(job);
        var file = new AdrRepositoryDocumentInventory.AdrFile(
                job.getSourcePath(), corpus.documentNumber(job.getSourcePath()).orElse(null),
                job.getContentHash(), job.getSourceId());
        var content = inventory.readDocument(corpus,
                job.getProjectId(), job.getSourceRepositoryId(), job.getTargetRevision(), file);
        IndexingResult result = chunkedIndexingService.index(job, content);
        if (result == IndexingResult.INDEXED || result == IndexingResult.SKIPPED) {
            runService.finalizeCoverage(job.getProjectId(), job.getSourceRepositoryId(), job.getGenerationId());
        }
        return result;
    }

    private static DocumentCorpus corpus(RetrievalIndexingQueueEntry job) {
        return DocumentCorpus.ofJobType(job.getSourceType()).orElseThrow();
    }
}
