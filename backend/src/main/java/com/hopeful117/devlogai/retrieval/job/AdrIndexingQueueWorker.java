package com.hopeful117.devlogai.retrieval.job;

import com.hopeful117.devlogai.retrieval.contract.IndexableDocument;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.AdrIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.AdrRepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import com.hopeful117.devlogai.retrieval.service.RetrievalDocumentIndexingService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.Map;

@Component
@RequiredArgsConstructor
public class AdrIndexingQueueWorker {

    private final AdrRepositoryDocumentInventory inventory;
    private final AdrIndexingRunService runService;
    private final RetrievalDocumentIndexingService indexingService;

    public void processInventory(RetrievalIndexingQueueEntry job) {
        var result = inventory.inventory(
                job.getProjectId(), job.getSourceRepositoryId(), job.getTargetRevision());
        boolean accepted = runService.acceptInventory(job.getProjectId(), job.getSourceRepositoryId(),
                job.getTargetRevision(), job.getGenerationId(), result, job);
        if (accepted && result.documents().isEmpty()) {
            runService.finalizeCoverage(job.getProjectId(), job.getSourceRepositoryId(), job.getGenerationId());
        }
    }

    public IndexingResult processDocument(RetrievalIndexingQueueEntry job) {
        var file = new AdrRepositoryDocumentInventory.AdrFile(
                job.getSourcePath(), adrNumber(job.getSourcePath()),
                job.getContentHash(), job.getSourceId());
        var content = inventory.readDocument(
                job.getProjectId(), job.getSourceRepositoryId(), job.getTargetRevision(), file);
        IndexingResult result = indexingService.index(indexable(job, content));
        if (result == IndexingResult.INDEXED || result == IndexingResult.SKIPPED) {
            runService.finalizeCoverage(job.getProjectId(), job.getSourceRepositoryId(), job.getGenerationId());
        }
        return result;
    }

    private IndexableDocument indexable(
            RetrievalIndexingQueueEntry job,
            AdrRepositoryDocumentInventory.AdrFileContent content
    ) {
        String title = "ADR-" + content.file().adrNumber();
        return new IndexableDocument() {
            @Override public java.util.UUID projectId() { return job.getProjectId(); }
            @Override public String sourceType() { return "ADR_DOCUMENT"; }
            @Override public java.util.UUID sourceId() { return job.getSourceId(); }
            @Override public java.util.UUID sourceRepositoryId() { return job.getSourceRepositoryId(); }
            @Override public java.util.UUID generationId() { return job.getGenerationId(); }
            @Override public String sourceRevision() { return job.getTargetRevision(); }
            @Override public String trustTier() { return "HUMAN_AUTHORED"; }
            @Override public String status() { return "CURRENT"; }
            @Override public String title() { return title; }
            @Override public String content() { return content.content(); }
            @Override public Map<String, Object> metadata() {
                return Map.of("path", content.file().path(),
                        "sourceRepositoryId", job.getSourceRepositoryId().toString());
            }
        };
    }

    private String adrNumber(String path) {
        String file = path.substring(path.lastIndexOf('/') + 1);
        return file.substring("ADR-".length(), file.length() - ".md".length());
    }
}
