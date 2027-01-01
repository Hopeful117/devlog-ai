package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidateDiscovery;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrOmission;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.entity.RetrievalCorpusGeneration;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalDocumentRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.retrieval.space.VectorQueryIsolation;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR;
import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ENGINEERING_STORY;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

/**
 * Story 0312: whole lifecycle of corpus generations over real Git repositories and PostgreSQL. The
 * embedding client is a double that counts document calls. The Story corpus, which no production
 * configuration can enable, is enabled here by replacing {@link CorpusIndexingPolicy}.
 */
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.adr-semantic.enabled=true",
        "devlog.retrieval.semantic.max-distance=0.99",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
class CorpusGenerationLifecyclePostgresIntegrationTest {

    private static final String MODEL = "text-embedding-3-small";
    private static final String SPACE = "vs1:legacy:text-embedding-3-small:1536:cosine:default-v1";
    private static final String QUESTION = "vector space identity isolation";
    private static final String BROKEN = "UNEMBEDDABLE";

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("pgvector/pgvector:pg17");

    @TempDir
    static Path workspace;

    @DynamicPropertySource
    static void workspaceRoot(DynamicPropertyRegistry registry) {
        registry.add("collection.workspace-root", workspace::toString);
    }

    @Autowired private CorpusIndexingRunService runService;
    @Autowired private RetrievalIndexingQueueProcessor queue;
    @Autowired private SemanticRetrievalContextCollector collector;
    @Autowired private RetrievalCorpusGenerationRepository generations;
    @Autowired private RetrievalDocumentRepository documents;
    @Autowired private VectorQueryIsolation isolation;
    @Autowired private PlatformTransactionManager transactions;
    @Autowired private JdbcTemplate jdbc;
    @MockitoBean private EmbeddingClient embeddingClient;
    @MockitoBean private CorpusIndexingPolicy policy;

    private final AtomicInteger documentCalls = new AtomicInteger();

    private record Scope(UUID projectId, UUID sourceId, Path repository) {}

    @BeforeEach
    void setUp() {
        jdbc.update("DELETE FROM retrieval_indexing_queue");
        when(policy.indexable()).thenReturn(List.of(ADR, ENGINEERING_STORY));
        when(embeddingClient.embed(anyList(), anyString(), any())).thenAnswer(call -> {
            String text = call.<List<String>>getArgument(0).getFirst();
            if (text.contains(BROKEN)) return Optional.empty();
            if (!text.equals(QUESTION)) documentCalls.incrementAndGet();
            return Optional.of(new EmbeddingResponse(List.of(RetrievalTestCorpus.vector(text)), MODEL, 1536));
        });
    }

    // --- equivalent revision (AC-4, AC-5, AC-6) ---

    @Test
    void identicalCorpusServesAnotherRevisionAndCreatesNoJobOnImport() {
        Scope scope = scope();
        writeAdrs(scope, 4);
        String indexed = commitAndImport(scope);
        UUID generation = index(ADR, scope, indexed);
        List<String> reference = hits(search(scope, indexed));
        assertThat(reference).hasSize(4);
        int calls = documentCalls.get();

        RetrievalTestCorpus.write(scope.repository(), "src/Main.java", "class Main {}");
        writeStories(scope, 2);
        String next = commitAndImport(scope);

        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), next, false)).isEqualTo(generation);
        assertThat(pendingJobs()).isZero();
        assertThat(hits(search(scope, next))).isEqualTo(reference);
        assertThat(generationCount(scope)).isEqualTo(1);
        assertThat(documentCalls).hasValue(calls);
        // The indexed revision stays usable although it is no longer the last import.
        assertThat(hits(search(scope, indexed))).isEqualTo(reference);
    }

    @Test
    void changedCorpusIsRefusedWithBothRevisionsAndMissingCommitIsTyped() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String indexed = commitAndImport(scope);
        index(ADR, scope, indexed);

        adr(scope, 1, "changed decision");
        String changed = RetrievalTestCorpus.commit(scope.repository());
        var mismatch = search(scope, changed);
        assertThat(mismatch.omission()).isEqualTo(AdrOmission.COVERAGE_REVISION_MISMATCH);
        assertThat(mismatch.coverageRevision()).isEqualTo(indexed);

        assertThat(search(scope, "f".repeat(40)).omission()).isEqualTo(AdrOmission.CORPUS_DIGEST_UNAVAILABLE);
    }

    /** AC-7: an unavailable digest schedules a new candidate; the import itself never fails. */
    @Test
    void unavailableDigestNeverFailsScheduling() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String indexed = commitAndImport(scope);
        UUID generation = index(ADR, scope, indexed);

        String unknown = "f".repeat(40);
        importRevision(scope, unknown);
        UUID next = runService.schedule(scope.projectId(), scope.sourceId(), unknown, false);

        assertThat(next).isNotNull().isNotEqualTo(generation);
        assertThat(generations.findActive(scope.projectId(), scope.sourceId(), ADR).orElseThrow().getGenerationId())
                .isEqualTo(generation);
    }

    /** A migrated generation has no digest; it benefits from the equivalence without reindexing. */
    @Test
    void generationWithoutStoredDigestIsComparedFromItsTargetRevision() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String indexed = commitAndImport(scope);
        UUID generation = index(ADR, scope, indexed);
        jdbc.update("UPDATE retrieval_corpus_generations SET corpus_digest = NULL WHERE generation_id = ?", generation);
        RetrievalTestCorpus.write(scope.repository(), "src/Main.java", "class Main {}");
        String next = commitAndImport(scope);

        assertThat(hits(search(scope, next))).hasSize(2);
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), next, false)).isEqualTo(generation);
    }

    // --- candidate lifecycle (AC-2, AC-3, AC-6, AC-10) ---

    @Test
    void failedCandidateLeavesTheActiveGenerationIntact() {
        Scope scope = scope();
        writeAdrs(scope, 4);
        String indexed = commitAndImport(scope);
        UUID active = index(ADR, scope, indexed);
        List<String> reference = hits(search(scope, indexed));

        adr(scope, 1, "vector space identity isolation rewritten");
        adr(scope, 2, BROKEN);
        String changed = commitAndImport(scope);
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), changed, false);
        while (pendingJobs() > 0) {
            queue.process();
            // Never a partial candidate, and always the same answer for the indexed content.
            assertThat(hits(search(scope, indexed))).isEqualTo(reference);
            assertThat(search(scope, changed).omission()).isEqualTo(AdrOmission.COVERAGE_REVISION_MISMATCH);
        }

        assertThat(generations.findById(candidate).orElseThrow().getStatus()).isEqualTo("INCOMPLETE");
        assertThat(chunks(candidate)).isPositive();
        assertThat(generations.findActive(scope.projectId(), scope.sourceId(), ADR).orElseThrow().getGenerationId())
                .isEqualTo(active);
    }

    @Test
    void candidateSurvivesUnrelatedImportsAndIsReplacedByOtherContent() {
        Scope scope = scope();
        writeAdrs(scope, 12);
        String first = commitAndImport(scope);
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), first, false);
        queue.process();  // inventory
        queue.process();  // ten of the twelve documents
        assertThat(status(candidate)).isEqualTo("IN_PROGRESS");

        RetrievalTestCorpus.write(scope.repository(), "src/Main.java", "class Main {}");
        String unrelated = commitAndImport(scope);
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), unrelated, false)).isEqualTo(candidate);

        int calls = documentCalls.get();
        adr(scope, 12, "another decision");
        String changed = commitAndImport(scope);
        UUID replacement = runService.schedule(scope.projectId(), scope.sourceId(), changed, false);
        assertThat(replacement).isNotEqualTo(candidate);
        assertThat(role(candidate)).isEqualTo("SUPERSEDED");
        assertThat(jdbc.queryForObject("""
                SELECT count(*) FROM retrieval_indexing_queue WHERE generation_id = ? AND status = 'PENDING'
                """, Integer.class, candidate)).isZero();

        drain();
        assertThat(role(replacement)).isEqualTo("ACTIVE");
        // Ten documents were already paid for by the superseded candidate.
        assertThat(documentCalls.get() - calls).isEqualTo(2);
        assertThat(chunks(candidate)).isZero();
    }

    @Test
    void candidateCompletesAfterAnUnrelatedImport() {
        Scope scope = scope();
        writeAdrs(scope, 12);
        String first = commitAndImport(scope);
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), first, false);
        queue.process();
        queue.process();
        RetrievalTestCorpus.write(scope.repository(), "src/Main.java", "class Main {}");
        String next = commitAndImport(scope);

        drain();

        assertThat(role(candidate)).isEqualTo("ACTIVE");
        assertThat(hits(search(scope, next))).isNotEmpty();
    }

    @Test
    void revertToActiveContentDropsTheCandidate() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String indexed = commitAndImport(scope);
        UUID active = index(ADR, scope, indexed);
        adr(scope, 1, "changed");
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), commitAndImport(scope), false);

        adr(scope, 1, "decision 1");
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), commitAndImport(scope), false))
                .isEqualTo(active);
        assertThat(role(candidate)).isEqualTo("SUPERSEDED");
    }

    @Test
    void replacementWithUnchangedContentMakesNoProviderCall() {
        Scope scope = scope();
        writeAdrs(scope, 5);
        String indexed = commitAndImport(scope);
        UUID first = index(ADR, scope, indexed);
        List<String> reference = hits(search(scope, indexed));
        int calls = documentCalls.get();
        // Forces a replacement: the stored digest no longer matches.
        jdbc.update("UPDATE retrieval_corpus_generations SET corpus_digest = 'x' WHERE generation_id = ?", first);
        RetrievalTestCorpus.write(scope.repository(), "src/Main.java", "class Main {}");
        String next = commitAndImport(scope);

        UUID second = index(ADR, scope, next);

        assertThat(second).isNotEqualTo(first);
        assertThat(documentCalls).hasValue(calls);
        assertThat(hits(search(scope, next))).isEqualTo(reference);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM retrieval_documents WHERE index_generation_id = ?",
                Integer.class, first)).isZero();
    }

    @Test
    void failureDuringActivationRollsBackCompletely() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String indexed = commitAndImport(scope);
        UUID active = index(ADR, scope, indexed);
        List<String> reference = hits(search(scope, indexed));
        adr(scope, 1, "changed");
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), commitAndImport(scope), false);
        jdbc.execute("""
                CREATE FUNCTION refuse_delete() RETURNS trigger LANGUAGE plpgsql AS
                $$ BEGIN RAISE EXCEPTION 'purge refused'; END $$
                """);
        jdbc.execute("""
                CREATE TRIGGER refuse_delete BEFORE DELETE ON retrieval_documents
                FOR EACH ROW EXECUTE FUNCTION refuse_delete()
                """);
        try {
            queue.process();
            queue.process();
            assertThat(jdbc.queryForList("SELECT last_error FROM retrieval_indexing_queue WHERE generation_id = ?",
                    String.class, candidate)).anySatisfy(error -> assertThat(error).contains("purge refused"));
            assertThat(role(active)).isEqualTo("ACTIVE");
            assertThat(role(candidate)).isEqualTo("CANDIDATE");
            assertThat(hits(search(scope, indexed))).isEqualTo(reference);
        } finally {
            jdbc.execute("DROP TRIGGER refuse_delete ON retrieval_documents");
            jdbc.execute("DROP FUNCTION refuse_delete()");
        }
        drain();
        assertThat(role(candidate)).isEqualTo("ACTIVE");
        assertThat(role(active)).isEqualTo("SUPERSEDED");
    }

    @Test
    void interruptedCandidateResumesWithoutRepeatingProviderCalls() {
        Scope scope = scope();
        writeAdrs(scope, 3);
        String revision = commitAndImport(scope);
        UUID candidate = runService.schedule(scope.projectId(), scope.sourceId(), revision, false);
        queue.process();
        queue.process();
        // As left by a process that stopped before it could record its last document.
        jdbc.update("UPDATE retrieval_corpus_generations SET role = 'CANDIDATE', status = 'IN_PROGRESS' "
                + "WHERE generation_id = ?", candidate);
        jdbc.update("""
                UPDATE retrieval_indexing_queue SET status = 'PROCESSING', claimed_at = now() - interval '1 hour'
                 WHERE generation_id = ? AND source_type = 'ADR_DOCUMENT' AND source_path LIKE '%ADR-003.md'
                """, candidate);
        int calls = documentCalls.get();

        drain();

        assertThat(role(candidate)).isEqualTo("ACTIVE");
        assertThat(documentCalls).hasValue(calls);
    }

    @Test
    void simultaneousSchedulesCreateOneCandidate() throws Exception {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String revision = commitAndImport(scope);
        CyclicBarrier start = new CyclicBarrier(4);
        Callable<UUID> schedule = () -> {
            start.await();
            return runService.schedule(scope.projectId(), scope.sourceId(), revision, false);
        };
        try (var threads = Executors.newFixedThreadPool(4)) {
            List<UUID> results = new ArrayList<>();
            for (var result : threads.invokeAll(List.of(schedule, schedule, schedule, schedule))) {
                results.add(result.get());
            }
            assertThat(results).doesNotContainNull().containsOnly(results.getFirst());
        }
        assertThat(generationCount(scope)).isEqualTo(1);
        assertThat(pendingJobs()).isEqualTo(1);
    }

    /** AC-3: readers running during replacements see a full generation or a typed reason. */
    @Test
    void searchesDuringActivationsNeverSeeAPartialGeneration() throws Exception {
        Scope scope = scope();
        writeAdrs(scope, 4);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        List<String> reference = hits(search(scope, revision));
        adr(scope, 1, "changed decision");
        String other = commitAndImport(scope);
        var stop = new java.util.concurrent.atomic.AtomicBoolean();
        try (var threads = Executors.newFixedThreadPool(2)) {
            Callable<Integer> reader = () -> {
                int read = 0;
                while (!stop.get()) {
                    var discovery = search(scope, revision);
                    if (discovery.omission() == null) {
                        assertThat(hits(discovery)).isEqualTo(reference);
                        read++;
                    } else {
                        assertThat(discovery.omission()).isIn(
                                AdrOmission.ACTIVE_GENERATION_CHANGED, AdrOmission.COVERAGE_REVISION_MISMATCH);
                    }
                }
                return read;
            };
            var readers = List.of(threads.submit(reader), threads.submit(reader));
            try {
                for (int round = 0; round < 10; round++) {
                    String next = round % 2 == 0 ? other : revision;
                    importRevision(scope, next);
                    index(ADR, scope, next);
                }
            } finally {
                stop.set(true);
            }
            for (var result : readers) assertThat(result.get()).isPositive();
        }
    }

    // --- crossed corpora (AC-1, AC-11, AC-13) ---

    @Test
    void corporaCompleteFailAndPurgeIndependently() {
        Scope scope = scope();
        writeAdrs(scope, 3);
        writeStories(scope, 40);
        String revision = commitAndImport(scope);
        UUID adrs = index(ADR, scope, revision);
        List<String> adrHits = hits(search(scope, revision));
        String adrRows = rows(ADR, scope);

        UUID stories = index(ENGINEERING_STORY, scope, revision);

        assertThat(rows(ADR, scope)).isEqualTo(adrRows);
        assertThat(hits(search(scope, revision))).isEqualTo(adrHits);
        assertThat(generations.findById(stories).orElseThrow())
                .returns(40, RetrievalCorpusGeneration::getIndexedDocuments)
                .returns("story-markdown-v1", RetrievalCorpusGeneration::getChunkerVersion);
        assertThat(storyHits(scope, stories, revision)).isNotEmpty().allMatch(path -> path.endsWith("/story.md"));

        // An ADR replacement purges ADR rows only.
        String storyRows = rows(ENGINEERING_STORY, scope);
        adr(scope, 1, "changed decision");
        String changed = commitAndImport(scope);
        UUID replacement = index(ADR, scope, changed);
        assertThat(rows(ENGINEERING_STORY, scope)).isEqualTo(storyRows);
        assertThat(chunks(adrs)).isZero();

        // A failing Story candidate changes nothing for ADRs or for the active Story generation.
        adrRows = rows(ADR, scope);
        story(scope, 1, BROKEN);
        String broken = commitAndImport(scope);
        UUID failed = index(ENGINEERING_STORY, scope, broken);
        assertThat(status(failed)).isEqualTo("INCOMPLETE");
        assertThat(rows(ADR, scope)).isEqualTo(adrRows);
        assertThat(role(replacement)).isEqualTo("ACTIVE");
        assertThat(role(stories)).isEqualTo("ACTIVE");
        assertThat(storyHits(scope, stories, revision)).isNotEmpty();
    }

    /**
     * Two corpora share one approximate index. A nearer and larger corpus can make a small one
     * unreachable in the HNSW graph, so the corpus search must not depend on it.
     */
    @Test
    void largerStoryCorpusDoesNotHideAdrsInTheSharedVectorIndex() {
        Scope scope = scope();
        writeAdrs(scope, 8);
        writeStories(scope, 1);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        UUID stories = index(ENGINEERING_STORY, scope, revision);
        List<String> before = hits(search(scope, revision));
        assertThat(before).hasSize(8);

        var random = new java.util.Random(312);
        List<Object[]> rows = new ArrayList<>();
        for (int ordinal = 100; ordinal < 1000; ordinal++) {
            float[] vector = RetrievalTestCorpus.vector(QUESTION);
            for (int noise = 0; noise < 3; noise++) vector[random.nextInt(vector.length)] += 0.4f;
            rows.add(new Object[] {ordinal, com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository
                    .vectorLiteral(vector), stories});
        }
        jdbc.batchUpdate("""
                INSERT INTO retrieval_document_chunks
                    (document_id, project_id, source_repository_id, source_id, generation_id, chunker_version,
                     ordinal, start_byte, end_byte, chunk_hash, vector_space_id, embedding, corpus)
                SELECT document_id, project_id, source_repository_id, source_id, generation_id, chunker_version,
                       ?, 0, 1, 'noise', vector_space_id, CAST(? AS vector), corpus
                  FROM retrieval_document_chunks WHERE generation_id = ? AND ordinal = 0
                """, rows);

        assertThat(hits(search(scope, revision))).isEqualTo(before);
        assertThat(indexedScan(() -> hits(search(scope, revision)))).isEqualTo(before);
    }

    /** A process that stops after its last document leaves a complete but inactive candidate. */
    @Test
    void completeCandidateIsActivatedByTheNextSchedule() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        String revision = commitAndImport(scope);
        UUID candidate = index(ADR, scope, revision);
        jdbc.update("UPDATE retrieval_corpus_generations SET role = 'CANDIDATE', status = 'IN_PROGRESS' "
                + "WHERE generation_id = ?", candidate);

        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), revision, false)).isEqualTo(candidate);
        assertThat(role(candidate)).isEqualTo("ACTIVE");
    }

    @Test
    void projectsSourcesAndVectorSpacesStayIsolated() {
        Scope first = scope();
        Scope second = scope();
        for (Scope scope : List.of(first, second)) {
            writeAdrs(scope, 2);
            writeStories(scope, 2);
        }
        String firstRevision = commitAndImport(first);
        String secondRevision = commitAndImport(second);
        for (DocumentCorpus corpus : List.of(ADR, ENGINEERING_STORY)) {
            UUID one = index(corpus, first, firstRevision);
            int calls = documentCalls.get();
            UUID two = index(corpus, second, secondRevision);
            // Identical content of another project is embedded again, never copied across projects.
            assertThat(documentCalls.get() - calls).isEqualTo(chunks(two));
            assertThat(find(corpus, first, two, firstRevision, SPACE)).isEmpty();
            assertThat(find(corpus, second, one, secondRevision, SPACE)).isEmpty();
            assertThat(find(corpus, first, one, firstRevision, "vs1:other")).isEmpty();
            assertThat(find(corpus, first, one, firstRevision, SPACE)).hasSize(2);
            DocumentCorpus other = corpus == ADR ? ENGINEERING_STORY : ADR;
            assertThat(find(other, first, one, firstRevision, SPACE)).isEmpty();
        }
    }

    @Test
    void storyCeilingsAreSeparateAndRefusalQueuesNoDocument() {
        Scope scope = scope();
        story(scope, 1, ("## Section\n\n" + "word ".repeat(1000) + "\n\n").repeat(40));
        String revision = commitAndImport(scope);
        UUID candidate = index(ENGINEERING_STORY, scope, revision);

        var generation = generations.findById(candidate).orElseThrow();
        assertThat(generation.getStatus()).isEqualTo("INCOMPLETE");
        assertThat(generation.getLastError()).startsWith("CHUNK_BUDGET_EXCEEDED: max-chunks-per-document")
                .endsWith("> 32");
        assertThat(documentCalls).hasValue(0);
    }

    @Test
    void corpusThatIsNotIndexableIsNeverScheduledOrSent() {
        Scope scope = scope();
        writeStories(scope, 2);
        String revision = commitAndImport(scope);
        UUID candidate = runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), revision, false);
        queue.process();
        when(policy.indexable()).thenReturn(List.of(ADR));

        assertThat(runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), revision, true)).isNull();
        queue.process();
        assertThat(chunks(candidate)).isZero();
        assertThat(documentCalls).hasValue(0);
    }

    // --- configured roots (Story 0329 AC-4, rules 2 and 4) ---

    @Test
    void changingTheRootStopsTheIndexAndSendsNothingUntilAnExplicitStart() {
        Scope scope = scope();
        writeAdrs(scope, 2);
        RetrievalTestCorpus.write(scope.repository(), "docs/architecture/adr/ADR-001-vector.md",
                "# ADR-001 vector space\n\n## Decision\n\nvector identity elsewhere\n");
        String revision = commitAndImport(scope);
        UUID old = index(ADR, scope, revision);
        int calls = documentCalls.get();
        jdbc.update("UPDATE sources SET adr_root = 'docs/architecture/adr' WHERE id = ?", scope.sourceId());

        assertThat(search(scope, revision).omission()).isEqualTo(AdrOmission.COVERAGE_ABSENT);
        // The import and the backfill, which start an index by themselves.
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), revision, false)).isNull();
        assertThat(pendingJobs()).isZero();
        assertThat(documentCalls).hasValue(calls);

        UUID started = index(ADR, scope, revision);

        assertThat(started).isNotEqualTo(old);
        assertThat(documentCalls.get() - calls).isEqualTo(1);
        assertThat(hits(search(scope, revision))).singleElement().asString()
                .startsWith("docs/architecture/adr/ADR-001-vector.md ");
        // Once started, later imports follow it again.
        RetrievalTestCorpus.write(scope.repository(), "docs/architecture/adr/ADR-002.md", "# ADR-002\n\nmore\n");
        String next = commitAndImport(scope);
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), next, false))
                .isNotNull().isNotEqualTo(started);
        drain();

        // Going back to the default root also waits for a start.
        jdbc.update("UPDATE sources SET adr_root = 'docs/decisions' WHERE id = ?", scope.sourceId());
        assertThat(search(scope, next).omission()).isEqualTo(AdrOmission.COVERAGE_ABSENT);
        assertThat(runService.schedule(scope.projectId(), scope.sourceId(), next, false)).isNull();
    }

    // --- helpers ---

    private Scope scope() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, '', 'ACTIVE', now(), now())
                """, projectId, "Corpus " + projectId, "corpus-" + projectId);
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'test', 'https://example.invalid/repo.git', TRUE, now(), now())
                """, sourceId, projectId);
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision, current_revision, checked_at)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, now())
                """, UUID.randomUUID(), projectId, sourceId, "0".repeat(40));
        return new Scope(projectId, sourceId, RetrievalTestCorpus.repository(workspace, sourceId));
    }

    private void writeAdrs(Scope scope, int count) {
        for (int number = 1; number <= count; number++) adr(scope, number, "decision " + number);
    }

    private void adr(Scope scope, int number, String body) {
        RetrievalTestCorpus.write(scope.repository(), "docs/decisions/ADR-%03d.md".formatted(number),
                "# ADR-%03d vector space\n\n## Decision\n\nvector identity %s\n".formatted(number, body));
    }

    private void writeStories(Scope scope, int count) {
        for (int number = 1; number <= count; number++) story(scope, number, "outcome " + number);
    }

    /** Closer to the question than any ADR. */
    private void story(Scope scope, int number, String body) {
        RetrievalTestCorpus.write(scope.repository(), "docs/stories/%04d-item/story.md".formatted(number),
                "# Story vector space identity isolation\n\n%s\n".formatted(body));
    }

    private String commitAndImport(Scope scope) {
        String revision = RetrievalTestCorpus.commit(scope.repository());
        importRevision(scope, revision);
        return revision;
    }

    private void importRevision(Scope scope, String revision) {
        jdbc.update("UPDATE project_source_freshness SET ingested_revision = ? WHERE source_id = ?",
                revision, scope.sourceId());
    }

    private UUID index(DocumentCorpus corpus, Scope scope, String revision) {
        UUID generation = runService.schedule(corpus, scope.projectId(), scope.sourceId(), revision, false);
        drain();
        return generation;
    }

    private void drain() {
        for (int run = 0; run < 200 && pendingJobs() > 0; run++) queue.process();
        assertThat(pendingJobs()).isZero();
    }

    private int pendingJobs() {
        return jdbc.queryForObject(
                "SELECT count(*) FROM retrieval_indexing_queue WHERE status IN ('PENDING', 'PROCESSING')",
                Integer.class);
    }

    private AdrCandidateDiscovery search(Scope scope, String revision) {
        return collector.discoverAdrCandidatesWithDiagnostics(
                RetrievalTestCorpus.request(scope.projectId(), scope.sourceId(), revision, QUESTION));
    }

    private static List<String> hits(AdrCandidateDiscovery discovery) {
        assertThat(discovery.omission()).isNull();
        return discovery.candidates().stream()
                .map(candidate -> candidate.path() + " " + candidate.distance() + " " + candidate.chunks()).toList();
    }

    private List<String> storyHits(Scope scope, UUID generation, String revision) {
        return find(ENGINEERING_STORY, scope, generation, revision, SPACE);
    }

    private List<String> find(DocumentCorpus corpus, Scope scope, UUID generation, String revision, String space) {
        return isolation.query(() -> documents.findCorpusCandidates(corpus, scope.projectId(), scope.sourceId(),
                        revision, generation, MODEL, space, corpus.chunkerVersion(), queryVector(), 80, 10, 0.99))
                .stream().map(RetrievalDocumentRepository.DocumentVectorHit::getSourcePath).toList();
    }

    private static String queryVector() {
        return com.hopeful117.devlogai.retrieval.chunking.DocumentChunkRepository
                .vectorLiteral(RetrievalTestCorpus.vector(QUESTION));
    }

    /** Forces the planner onto the shared HNSW index. */
    private <T> T indexedScan(java.util.function.Supplier<T> query) {
        return new TransactionTemplate(transactions).execute(status -> {
            jdbc.execute("SET LOCAL enable_seqscan = off");
            jdbc.execute("SET LOCAL enable_bitmapscan = off");
            jdbc.execute("SET LOCAL enable_sort = off");
            return query.get();
        });
    }

    private String rows(DocumentCorpus corpus, Scope scope) {
        return jdbc.queryForObject("""
                SELECT (SELECT jsonb_agg(to_jsonb(ch) ORDER BY ch.id)::text FROM retrieval_document_chunks ch
                         WHERE ch.project_id = ? AND ch.corpus = ?)
                    || (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.id)::text FROM retrieval_documents d
                         WHERE d.project_id = ? AND d.source_type = ?)
                    || (SELECT jsonb_agg(to_jsonb(g) ORDER BY g.generation_id)::text
                          FROM retrieval_corpus_generations g WHERE g.project_id = ? AND g.corpus = ?)
                """, String.class, scope.projectId(), corpus.name(), scope.projectId(), corpus.documentJobType(),
                scope.projectId(), corpus.name());
    }

    private int chunks(UUID generation) {
        return jdbc.queryForObject("SELECT count(*) FROM retrieval_document_chunks WHERE generation_id = ?",
                Integer.class, generation);
    }

    private int generationCount(Scope scope) {
        return jdbc.queryForObject("SELECT count(*) FROM retrieval_corpus_generations WHERE project_id = ?",
                Integer.class, scope.projectId());
    }

    private String role(UUID generation) {
        return generations.findById(generation).orElseThrow().getRole().name();
    }

    private String status(UUID generation) {
        return generations.findById(generation).orElseThrow().getStatus();
    }
}
