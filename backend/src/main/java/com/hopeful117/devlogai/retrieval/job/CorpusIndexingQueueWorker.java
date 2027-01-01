package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.retrieval.chunking.ChunkedDocumentIndexingService;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
@RequiredArgsConstructor
public class CorpusIndexingQueueWorker {

    private final RepositoryDocumentInventory inventory;
    private final CorpusIndexingRunService runService;
    private final ChunkedDocumentIndexingService chunkedIndexingService;
    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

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
        var file = new RepositoryDocumentInventory.DocumentFile(
                job.getSourcePath(), corpus.documentNumber(
                        documentRoots.rootsFor(job.getSourceRepositoryId()).root(corpus), job.getSourcePath())
                        .orElse(null),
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
