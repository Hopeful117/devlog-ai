package com.hopeful117.devlogai.retrieval.chunking;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory;
import com.hopeful117.devlogai.retrieval.service.IndexingResult;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * Indexes one corpus document of a generation as deterministic chunks
 * (Story 0269 D3/D4).
 *
 * <ul>
 *   <li>One chunk per embedding call: one quota admission equals one provider request.</li>
 *   <li>Resume: chunks already present in the generation are skipped.</li>
 *   <li>Reuse: an identical chunk (same repository, vector space and chunker version)
 *       is copied without a provider call.</li>
 *   <li>No provider call is made inside a database transaction; every write
 *       re-checks under lock that the generation is still authoritative.</li>
 * </ul>
 */
@Service
public class ChunkedDocumentIndexingService {

    private static final Logger log = LoggerFactory.getLogger(ChunkedDocumentIndexingService.class);

    private final DocumentChunkRepository chunkRepository;
    private final CorpusIndexingRunService runService;
    private final EmbeddingClient embeddingClient;
    private final EmbeddingClientProperties embeddingProperties;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final CorpusIndexingPolicy corpusPolicy;
    private final TransactionTemplate transaction;

    public ChunkedDocumentIndexingService(DocumentChunkRepository chunkRepository, CorpusIndexingRunService runService,
            EmbeddingClient embeddingClient, EmbeddingClientProperties embeddingProperties,
            VectorSpaceIdentityResolver vectorSpaceResolver, CorpusIndexingPolicy corpusPolicy,
            PlatformTransactionManager transactionManager) {
        this.chunkRepository = chunkRepository;
        this.runService = runService;
        this.embeddingClient = embeddingClient;
        this.embeddingProperties = embeddingProperties;
        this.vectorSpaceResolver = vectorSpaceResolver;
        this.corpusPolicy = corpusPolicy;
        this.transaction = new TransactionTemplate(transactionManager);
    }

    public IndexingResult index(RetrievalIndexingQueueEntry job,
            RepositoryDocumentInventory.DocumentFileContent content) {
        DocumentCorpus corpus = DocumentCorpus.ofJobType(job.getSourceType())
                .orElseThrow(() -> new IllegalStateException("Queue job does not belong to a document corpus"));
        // Story 0312: last check before content can reach the provider.
        if (!corpusPolicy.indexable().contains(corpus)) return IndexingResult.DISABLED;
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (vectorSpaceId == null) {
            log.warn("Embedding vector space is not configured; not indexing {}", job.getSourcePath());
            return IndexingResult.EMBEDDING_FAILED;
        }
        List<DocumentChunk> chunks = corpus.chunk(content.file().number(), content.content());
        String model = embeddingProperties.defaultModel();

        Optional<UUID> parentId = transaction.execute(status -> {
            if (!current(job)) return Optional.<UUID>empty();
            return Optional.of(chunkRepository.upsertParent(corpus, job.getProjectId(), job.getSourceRepositoryId(),
                    job.getGenerationId(), job.getSourceId(), job.getTargetRevision(),
                    corpus.documentTitle(content.file().number()), content.content(), content.file().contentHash(), model,
                    DocumentChunkRepository.metadataJson(Map.of(
                            "path", content.file().path(),
                            "sourceRepositoryId", job.getSourceRepositoryId().toString(),
                            "chunkerVersion", corpus.chunkerVersion()))));
        });
        if (parentId == null || parentId.isEmpty()) return IndexingResult.STALE;

        int embedded = 0;
        int reused = 0;
        for (DocumentChunk chunk : chunks) {
            if (chunkRepository.existsInGeneration(
                    job.getGenerationId(), job.getSourceId(), chunk.ordinal(), chunk.chunkHash())) {
                continue;
            }
            Optional<String> reusable = chunkRepository.findReusableVector(corpus, job.getProjectId(),
                    job.getSourceRepositoryId(), vectorSpaceId, corpus.chunkerVersion(), chunk.chunkHash());
            String vector;
            if (reusable.isPresent()) {
                vector = reusable.get();
                reused++;
            } else {
                Optional<String> fresh = embed(chunk, model);
                if (fresh.isEmpty()) return IndexingResult.EMBEDDING_FAILED;
                vector = fresh.get();
                embedded++;
            }
            Boolean written = transaction.execute(status -> {
                if (!current(job)) return false;
                chunkRepository.insert(corpus, parentId.get(), job.getProjectId(), job.getSourceRepositoryId(),
                        job.getSourceId(), job.getGenerationId(), vectorSpaceId, chunk, vector);
                return true;
            });
            if (!Boolean.TRUE.equals(written)) return IndexingResult.STALE;
        }
        log.debug("Indexed {} chunks={} embedded={} reused={}",
                job.getSourcePath(), chunks.size(), embedded, reused);
        return IndexingResult.INDEXED;
    }

    private boolean current(RetrievalIndexingQueueEntry job) {
        return runService.lockCurrentChunkGeneration(job.getProjectId(), job.getSourceRepositoryId(),
                job.getTargetRevision(), job.getGenerationId());
    }

    private Optional<String> embed(DocumentChunk chunk, String model) {
        // Quota suspension propagates so the queue keeps the job pending (Story 0267).
        Optional<EmbeddingResponse> response = embeddingClient.embed(
                List.of(chunk.embeddedText()), model, EmbeddingRole.DOCUMENT);
        if (response.isEmpty()) return Optional.empty();
        EmbeddingResponse embedding = response.get();
        if (embedding.embeddings().size() != 1
                || embedding.dimensions() != 1536
                || embedding.embeddings().getFirst().length != 1536
                || !model.equals(embedding.requestedModel())
                || !vectorSpaceResolver.compatible(embedding)) {
            log.warn("Document chunk embedding is incompatible; not persisted");
            return Optional.empty();
        }
        return Optional.of(DocumentChunkRepository.vectorLiteral(embedding.embeddings().getFirst()));
    }
}
