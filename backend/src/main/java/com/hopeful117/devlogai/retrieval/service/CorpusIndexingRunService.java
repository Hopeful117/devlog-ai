package com.hopeful117.devlogai.retrieval.service;

import com.hopeful117.devlogai.followup.FollowUpCode;
import com.hopeful117.devlogai.followup.RetrySchedule;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkPlan;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkPlanner;
import com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration.Role;
import com.hopeful117.devlogai.retrieval.entity.RetrievalIndexingQueueEntry;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.space.VectorSpaceIdentityResolver;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class CorpusIndexingRunService {

    private final JdbcTemplate jdbc;
    private final RetrievalCorpusGenerationRepository generationRepository;
    private final RetrievalIndexingQueueRepository queueRepository;
    private final RetrievalDocumentRepository documentRepository;
    private final VectorSpaceIdentityResolver vectorSpaceResolver;
    private final DocumentChunkPlanner chunkPlanner;
    private final DocumentChunkRepository chunkRepository;
    private final CorpusDigestService digestService;
    private final CorpusIndexingPolicy corpusPolicy;
    private final Clock clock;
    private DocumentRootsResolver documentRoots = DocumentRootsResolver.DEFAULTS;

    @Autowired
    public void setDocumentRoots(DocumentRootsResolver documentRoots) {
        this.documentRoots = documentRoots;
    }

    @Value("${devlog.retrieval.embedding.default-model:text-embedding-3-small}")
    private String configuredModel;

    /** The automatic start of an ADR index: on import and by the backfill. */
    @Transactional
    public UUID schedule(UUID projectId, UUID sourceId, String targetRevision, boolean retryFailed) {
        if (awaitsExplicitStart(DocumentCorpus.ADR, projectId, sourceId)) return null;
        return schedule(DocumentCorpus.ADR, projectId, sourceId, targetRevision, retryFailed);
    }

    /**
     * Story 0329 D5: once a root has been configured, nothing is sent from it until someone starts its index,
     * even on a followed repository.
     */
    private boolean awaitsExplicitStart(DocumentCorpus corpus, UUID projectId, UUID sourceId) {
        DocumentRoots roots = documentRoots.rootsFor(sourceId);
        return roots.configured(corpus) && generationRepository.findActive(projectId, sourceId, corpus)
                .filter(generation -> generation.builtFor(corpus, roots)).isEmpty()
                && generationRepository.findCandidate(projectId, sourceId, corpus)
                        .filter(generation -> generation.builtFor(corpus, roots)).isEmpty();
    }

    /**
     * Returns the generation that covers the corpus at the ingested revision, creating a candidate
     * only when none does (Story 0312). The checkpoint row is locked before any generation row, so
     * sync, indexing and activation use the same serialization order.
     */
    @Transactional
    public UUID schedule(DocumentCorpus corpus, UUID projectId, UUID sourceId, String targetRevision,
            boolean retryFailed) {
        if (!indexable(corpus)) {
            return null;
        }
        // Story 0268 D1: without a Core-configured vector space no generation may exist.
        String vectorSpaceId = vectorSpaceResolver.expectedKey().orElse(null);
        if (vectorSpaceId == null) {
            return null;
        }
        String ingested = lockScope(projectId, sourceId);
        if (ingested == null || !ingested.equalsIgnoreCase(targetRevision)) {
            return null;
        }

        // A process may have stopped between its last document and the activation.
        generationRepository.findCandidate(projectId, sourceId, corpus)
                .ifPresent(unfinished -> finalizeCoverage(projectId, sourceId, unfinished.getGenerationId()));
        var active = generationRepository.findActive(projectId, sourceId, corpus).orElse(null);
        var candidate = generationRepository.findCandidate(projectId, sourceId, corpus).orElse(null);
        if (active != null && currentConfiguration(active) && sameContent(active, targetRevision)) {
            if (candidate != null) supersede(candidate);
            return active.getGenerationId();
        }
        if (candidate != null && currentConfiguration(candidate) && continues(candidate, targetRevision, retryFailed)) {
            return candidate.getGenerationId();
        }
        if (candidate != null) supersede(candidate);

        UUID generation = UUID.randomUUID();
        generationRepository.save(RetrievalCorpusGeneration.builder()
                .generationId(generation)
                .projectId(projectId)
                .sourceRepositoryId(sourceId)
                .corpus(corpus)
                .documentRoot(documentRoots.rootsFor(sourceId).root(corpus))
                .role(Role.CANDIDATE)
                .targetRevision(targetRevision)
                .embeddingModel(configuredModel)
                .vectorSpaceId(vectorSpaceId)
                .chunkerVersion(corpus.chunkerVersion())
                .status("PENDING")
                .attempt(1)
                .startedAt(Instant.now())
                .build());

        queueRepository.save(RetrievalIndexingQueueEntry.builder()
                .projectId(projectId)
                .sourceRepositoryId(sourceId)
                .sourceType(corpus.inventoryJobType())
                .sourceId(sourceId)
                .targetRevision(targetRevision)
                .generationId(generation)
                .queuedAt(Instant.now())
                .status("PENDING")
                .attempts(0)
                .build());
        return generation;
    }

    /**
     * Story 0313: follows an import for a corpus whose first index, and any rebuild after a
     * configuration change, must be started explicitly. Returns null when nothing may start.
     */
    @Transactional
    public UUID update(DocumentCorpus corpus, UUID projectId, UUID sourceId, String targetRevision) {
        if (!indexable(corpus)) return null;
        lockScope(projectId, sourceId);
        return usableActive(corpus, projectId, sourceId)
                ? schedule(corpus, projectId, sourceId, targetRevision, false) : null;
    }

    /**
     * Story 0319 D3: starts again an ADR index whose automatic retry is due, on the path of an explicit
     * start. Returns null when nothing was started; the due time then stays, for a later pass.
     */
    @Transactional
    public UUID retryDue(UUID projectId, UUID sourceId, UUID generation) {
        String ingested = lockScope(projectId, sourceId);
        var failed = generationRepository.findById(generation)
                .filter(candidate -> candidate.getRole() == Role.CANDIDATE
                        && candidate.getCorpus() == DocumentCorpus.ADR
                        && "INCOMPLETE".equals(candidate.getStatus())
                        && candidate.builtFor(DocumentCorpus.ADR, documentRoots.rootsFor(sourceId))
                        && candidate.getNextAttemptAt() != null
                        && !candidate.getNextAttemptAt().isAfter(clock.instant()))
                .orElse(null);
        if (failed == null || ingested == null) return null;
        UUID started = schedule(DocumentCorpus.ADR, projectId, sourceId, ingested, true);
        if (started != null && !started.equals(generation) && ingested.equalsIgnoreCase(failed.getTargetRevision())) {
            generationRepository.findById(started).filter(next -> next.getRole() == Role.CANDIDATE).ifPresent(next -> {
                next.setAttempt(attempts(failed) + 1);
                next.setFailingSince(failed.getFailingSince());
                generationRepository.save(next);
            });
        }
        return started;
    }

    /** Story 0319: only ADRs, the corpus that the owner allowed to be sent without asking, retry by themselves. */
    private void fail(RetrievalCorpusGeneration generation, FollowUpCode code, String message) {
        Instant now = clock.instant();
        generation.setStatus("INCOMPLETE");
        generation.setLastError(message);
        generation.setFailureCode(code);
        generation.setAttempt(attempts(generation));
        if (generation.getFailingSince() == null) generation.setFailingSince(now);
        generation.setNextAttemptAt(generation.getCorpus() == DocumentCorpus.ADR && !code.lasting()
                ? RetrySchedule.bounded(attempts(generation), now) : null);
        generationRepository.save(generation);
    }

    private static int attempts(RetrievalCorpusGeneration generation) {
        return generation.getAttempt() == null ? 1 : generation.getAttempt();
    }

    /** Story 0313: whether no index will appear or be refreshed until someone starts one. */
    @Transactional(readOnly = true)
    public boolean explicitStartRequired(DocumentCorpus corpus, UUID projectId, UUID sourceId) {
        return !usableActive(corpus, projectId, sourceId)
                && generationRepository.findCandidate(projectId, sourceId, corpus)
                        .filter(this::currentConfiguration)
                        .filter(candidate -> !"INCOMPLETE".equals(candidate.getStatus())).isEmpty();
    }

    private boolean usableActive(DocumentCorpus corpus, UUID projectId, UUID sourceId) {
        return generationRepository.findActive(projectId, sourceId, corpus)
                .filter(this::currentConfiguration).isPresent();
    }

    /**
     * Story 0320: latest known revision whose corpus content the active index covers. That is the imported
     * revision when its content is the same, otherwise the revision the index was built on.
     */
    @Transactional(readOnly = true)
    public Optional<String> coveredRevision(DocumentCorpus corpus, UUID projectId, UUID sourceId, String imported) {
        return generationRepository.findActive(projectId, sourceId, corpus).filter(this::currentConfiguration)
                .map(active -> imported != null && sameContent(active, imported)
                        ? imported : active.getTargetRevision());
    }

    public boolean indexable(DocumentCorpus corpus) {
        return corpusPolicy.indexable().contains(corpus);
    }

    /**
     * A failed candidate is kept only for the revision it failed on, without an explicit retry:
     * a later import starts a new one, as it did before Story 0312.
     */
    private boolean continues(RetrievalCorpusGeneration candidate, String targetRevision, boolean retryFailed) {
        if ("INCOMPLETE".equals(candidate.getStatus())) {
            return !retryFailed && candidate.getTargetRevision().equalsIgnoreCase(targetRevision);
        }
        return sameContent(candidate, targetRevision);
    }

    /** An unavailable digest counts as different content: indexing again is safe, skipping is not. */
    private boolean sameContent(RetrievalCorpusGeneration generation, String revision) {
        return digestService.compare(generation, revision) == CorpusDigestService.Match.IDENTICAL;
    }

    /** Flushed at once: the partial unique indexes allow one generation per role. */
    private void supersede(RetrievalCorpusGeneration generation) {
        generation.setRole(Role.SUPERSEDED);
        generationRepository.saveAndFlush(generation);
        queueRepository.markPendingStale(generation.getGenerationId());
    }

    @Transactional
    public boolean acceptInventory(UUID projectId, UUID sourceId, String revision,
            UUID generation, RepositoryDocumentInventory.Inventory inventory,
            RetrievalIndexingQueueEntry inventoryJob) {
        var coverage = lockCandidate(projectId, sourceId, generation).orElse(null);
        if (coverage == null
                || !revision.equalsIgnoreCase(coverage.getTargetRevision())
                || !sourceId.equals(inventory.commit().sourceId())
                || !revision.equalsIgnoreCase(inventory.commit().objectId())) {
            inventoryJob.setStatus("STALE");
            inventoryJob.setLastError("Inventory generation or revision is no longer authoritative");
            inventoryJob.setClaimedAt(null);
            queueRepository.save(inventoryJob);
            return false;
        }

        var plannedSources = inventory.documents().stream()
                .map(RepositoryDocumentInventory.DocumentFile::sourceId).collect(java.util.stream.Collectors.toSet());
        if (!plannedSources.equals(inventory.chunksBySource().keySet())) {
            throw new IllegalStateException("Inventory chunk plan does not match its documents");
        }
        // Story 0269 D6: plan and budgets are settled before any document job exists.
        DocumentChunkPlan plan = chunkPlanner.plan(coverage.getCorpus(), projectId, sourceId, coverage.getVectorSpaceId(),
                inventory.chunksBySource());
        coverage.setInventoryDigest(inventory.digest());
        coverage.setCorpusDigest(inventory.corpusDigest());
        coverage.setExpectedDocuments(inventory.documents().size());
        coverage.setIndexedDocuments(0);
        coverage.setFailedDocuments(0);
        coverage.setExpectedChunks(plan.totalChunks());
        coverage.setIndexedChunks(0);
        coverage.setPlannedProviderCalls(plan.providerCalls());
        coverage.setChunkPlanDigest(plan.digest());
        if (!plan.withinBudget()) {
            fail(coverage, plan.verdict() == DocumentChunkPlan.Verdict.CONTENT_GUARD_BLOCKED
                            ? FollowUpCode.CONTENT_BLOCKED : FollowUpCode.INDEX_BUDGET_EXCEEDED,
                    plan.verdict().name() + ": " + plan.verdictReason());
            inventoryJob.setStatus("DONE");
            inventoryJob.setLastError(plan.verdict().name());
            inventoryJob.setClaimedAt(null);
            queueRepository.save(inventoryJob);
            return false;
        }
        coverage.setStatus("IN_PROGRESS");
        coverage.setLastError(null);
        generationRepository.save(coverage);

        for (RepositoryDocumentInventory.DocumentFile file : inventory.documents()) {
            queueRepository.save(RetrievalIndexingQueueEntry.builder()
                    .projectId(projectId)
                    .sourceRepositoryId(sourceId)
                    .sourceType(coverage.getCorpus().documentJobType())
                    .sourceId(file.sourceId())
                    .sourcePath(file.path())
                    .contentHash(file.contentHash())
                    .targetRevision(revision)
                    .generationId(generation)
                    .queuedAt(Instant.now())
                    .status("PENDING")
                    .attempts(0)
                    .lastError(null)
                    .build());
        }
        inventoryJob.setStatus("DONE");
        inventoryJob.setClaimedAt(null);
        queueRepository.save(inventoryJob);
        return true;
    }

    /**
     * Activates a candidate whose documents and chunks are all present. Until this transaction
     * commits, the previous active generation keeps serving searches.
     */
    @Transactional
    public void finalizeCoverage(UUID projectId, UUID sourceId, UUID generation) {
        finalizeCoverage(projectId, sourceId, generation, FollowUpCode.INTERNAL);
    }

    /** {@code failureCode} is the cause of the document failure that led here, if any. */
    @Transactional
    public void finalizeCoverage(UUID projectId, UUID sourceId, UUID generation, FollowUpCode failureCode) {
        var coverage = lockCandidate(projectId, sourceId, generation)
                .filter(candidate -> "IN_PROGRESS".equals(candidate.getStatus())).orElse(null);
        if (coverage == null) {
            return;
        }
        DocumentCorpus corpus = coverage.getCorpus();

        var jobs = queueRepository.findByGenerationIdAndSourceType(generation, corpus.documentJobType());
        long failed = jobs.stream().filter(job -> "FAILED".equals(job.getStatus())).count();
        long stale = jobs.stream().filter(job -> "STALE".equals(job.getStatus())).count();
        long done = jobs.stream().filter(job -> "DONE".equals(job.getStatus())).count();
        if (failed > 0 || stale > 0) {
            coverage.setFailedDocuments((int) (failed + stale));
            coverage.setIndexedDocuments((int) done);
            fail(coverage, failureCode, "One or more document indexing jobs failed or became stale");
            return;
        }
        if (done != coverage.getExpectedDocuments() || jobs.size() != coverage.getExpectedDocuments()) {
            return;
        }

        for (RetrievalIndexingQueueEntry job : jobs) {
            if (job.getSourcePath() == null
                    || !documentRepository
                    .existsByProjectIdAndSourceRepositoryIdAndSourceTypeAndSourceIdAndSourceRevisionAndIndexGenerationIdAndEmbeddingModelAndContentHash(
                            projectId, sourceId, corpus.documentJobType(), job.getSourceId(),
                            coverage.getTargetRevision(), generation, coverage.getEmbeddingModel(),
                            job.getContentHash())) {
                coverage.setFailedDocuments(1);
                fail(coverage, FollowUpCode.INTERNAL, "Indexed document rows do not match the complete inventory");
                return;
            }
        }

        // Story 0269 D6: COMPLETE only when every planned chunk has a vector in this generation.
        int indexedChunks = chunkRepository.countInGeneration(projectId, sourceId, generation,
                coverage.getVectorSpaceId(), coverage.getChunkerVersion());
        if (indexedChunks != coverage.getExpectedChunks()) {
            coverage.setIndexedChunks(indexedChunks);
            fail(coverage, FollowUpCode.INTERNAL, "Indexed document chunks do not match the generation plan");
            return;
        }

        generationRepository.findActive(projectId, sourceId, corpus).ifPresent(this::supersede);
        coverage.setIndexedDocuments((int) done);
        coverage.setIndexedChunks(indexedChunks);
        coverage.setFailedDocuments(0);
        coverage.setStatus("COMPLETE");
        coverage.setRole(Role.ACTIVE);
        coverage.setCompletedAt(Instant.now());
        coverage.setLastError(null);
        coverage.setFailingSince(null);
        generationRepository.saveAndFlush(coverage);
        chunkRepository.deleteOutsideGeneration(corpus, projectId, sourceId, generation);
    }

    @Transactional
    public void markInventoryFailure(RetrievalIndexingQueueEntry entry, FollowUpCode code, String message) {
        if (entry.getGenerationId() == null || entry.getSourceRepositoryId() == null) return;
        lockScope(entry.getProjectId(), entry.getSourceRepositoryId());
        var coverage = generationRepository.findById(entry.getGenerationId())
                .filter(generation -> generation.getRole() == Role.CANDIDATE).orElse(null);
        if (coverage == null) return;
        coverage.setFailedDocuments(Math.max(1, coverage.getFailedDocuments()));
        fail(coverage, code, message);
    }

    /** Serializes every writer of a project source and returns its last ingested revision. */
    private String lockScope(UUID projectId, UUID sourceId) {
        return jdbc.query("""
                        SELECT ingested_revision
                        FROM project_source_freshness
                        WHERE project_id = ? AND source_id = ?
                        FOR UPDATE
                        """,
                result -> result.next() ? result.getString(1) : null,
                projectId, sourceId);
    }

    public String configuredModel() {
        return configuredModel;
    }

    /**
     * Locks the scope and tells whether chunk writes for this generation are still authoritative.
     * It does not depend on the last import: the target commit is immutable (Story 0312).
     * Must be called inside a transaction.
     */
    public boolean lockCurrentChunkGeneration(UUID projectId, UUID sourceId, String revision, UUID generation) {
        return lockCandidate(projectId, sourceId, generation)
                .filter(candidate -> "IN_PROGRESS".equals(candidate.getStatus())
                        && candidate.getTargetRevision().equalsIgnoreCase(revision))
                .isPresent();
    }

    /** The candidate of a scope, under lock, if it still matches the current configuration. */
    private Optional<RetrievalCorpusGeneration> lockCandidate(UUID projectId, UUID sourceId, UUID generation) {
        lockScope(projectId, sourceId);
        return generationRepository.findById(generation)
                .filter(candidate -> candidate.getRole() == Role.CANDIDATE
                        && projectId.equals(candidate.getProjectId())
                        && sourceId.equals(candidate.getSourceRepositoryId())
                        && currentConfiguration(candidate));
    }

    public boolean vectorSpaceConfigured() {
        return vectorSpaceResolver.expectedKey().isPresent();
    }

    /** Story 0268 D3, 0269 D1, 0329: another model, vector space, chunker or root requires a new generation. */
    private boolean currentConfiguration(RetrievalCorpusGeneration generation) {
        return generation.builtFor(generation.getCorpus(),
                        documentRoots.rootsFor(generation.getSourceRepositoryId()))
                && configuredModel.equals(generation.getEmbeddingModel())
                && generation.getCorpus().chunkerVersion().equals(generation.getChunkerVersion())
                && vectorSpaceResolver.expectedKey()
                        .map(expected -> expected.equals(generation.getVectorSpaceId()))
                        .orElse(false);
    }
}
