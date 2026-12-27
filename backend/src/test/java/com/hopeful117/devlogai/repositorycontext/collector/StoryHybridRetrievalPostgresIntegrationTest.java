package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.projectfreshness.RepositoryRevisionIngestedEvent;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.retrieval.RetrievalTestCorpus;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector.AdrCandidate;
import com.hopeful117.devlogai.retrieval.config.CorpusIndexingPolicy;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Supplier;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR;
import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ENGINEERING_STORY;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.delivered;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.paths;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.when;

/**
 * Story 0313: from indexing to the final context, over real Git repositories, PostgreSQL and the
 * production collectors. The provider is a double: a question gets the vector of the document text
 * that contains its target word. This proves the mechanics and says nothing about search quality.
 */
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.adr-semantic.enabled=true",
        "devlog.retrieval.story-semantic.enabled=true",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
@ExtendWith(OutputCaptureExtension.class)
class StoryHybridRetrievalPostgresIntegrationTest {

    private static final String MODEL = "text-embedding-3-small";
    /** Shares no word with the target Story. */
    private static final String QUESTION = "Pourquoi les colis arrivent-ils en retard ?";
    private static final String TARGET = "docs/stories/0003-item/story.md";
    private static final String TARGET_TEXT = "# Story 0003 — Courier ledger\n\n## Status\n\nCLOSED by the owner.\n\n"
            + "## Decision\n\nThe courierledger reconciles parcel weights every night.\n";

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
    @Autowired private ApplicationEventPublisher events;
    @Autowired private PlatformTransactionManager transactions;
    @Autowired private JdbcTemplate jdbc;
    @MockitoBean private EmbeddingClient embeddingClient;
    @MockitoBean private CorpusIndexingPolicy policy;

    private final List<String> sent = new CopyOnWriteArrayList<>();
    private final List<String> asked = new CopyOnWriteArrayList<>();
    private final List<EngineeringStory> registered = new ArrayList<>();
    private String questionTarget = "courierledger";
    private Supplier<Optional<EmbeddingResponse>> questionAnswer = () -> embedding(
            sent.stream().filter(text -> text.contains(questionTarget)).findFirst().orElse("nothing indexed"));

    private record Scope(UUID projectId, UUID sourceId, Path repository) {}

    @BeforeEach
    void setUp() {
        jdbc.update("DELETE FROM retrieval_indexing_queue");
        when(policy.indexable()).thenReturn(List.of(ADR, ENGINEERING_STORY));
        when(embeddingClient.embed(anyList(), anyString(), any())).thenAnswer(call -> {
            String text = call.<List<String>>getArgument(0).getFirst();
            if (text.endsWith("?")) {
                asked.add(text);
                return questionAnswer.get();
            }
            sent.add(text);
            return embedding(text);
        });
    }

    @Test
    void aStorySharingNoWordWithTheQuestionIsDeliveredFromItsFile(CapturedOutput output) {  // AC-1, AC-4, AC-7, AC-15
        Scope scope = corpus(8, 6);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        index(ENGINEERING_STORY, scope, revision);

        RepositoryContext context = pipeline(scope, revision).ask(QUESTION);

        assertThat(paths(delivered(context, "STORY_DOCUMENT"))).containsExactly(TARGET);
        RepositoryEvidence evidence = delivered(context, "STORY_DOCUMENT").getFirst();
        assertThat(evidence.content().text()).isEqualTo(TARGET_TEXT);
        assertThat(evidence.content().revision()).isEqualTo(revision);
        assertThat(evidence.extractionMetadata())
                .containsEntry("discoveryChannels", "QUESTION_SEMANTIC")
                .containsEntry("storyRegistryStatus", "COMPLETED")
                .containsEntry("deliveredCharacterRanges", "0-" + TARGET_TEXT.length());
        assertThat(asked).containsExactly(QUESTION);  // one vector for both corpora
        assertThat(context.evidence().stream().filter(item -> item.kind().endsWith("_DOCUMENT"))
                .filter(item -> item.content() != null && item.content().text() != null)
                .mapToInt(item -> item.content().text().length()).sum()).isLessThanOrEqualTo(12_000);
        assertThat(context.usedTokens()).isLessThanOrEqualTo(6_000);
        assertThat(String.join("\n", context.warnings())).doesNotContain("colis", "courierledger");
        assertThat(output.getAll()).doesNotContain("colis", "courierledger");
    }

    @Test
    void failuresLeaveTheLexicalResultUntouchedAndAskAtMostOnce() {  // AC-2, AC-3, AC-4
        Scope scope = corpus(8, 6);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        index(ENGINEERING_STORY, scope, revision);
        String question = "How does the courierledger reconcile parcel weights?";

        questionAnswer = Optional::empty;  // what the client returns while the quota is suspended
        assertOnlyLexical(scope, revision, question, "QUERY_EMBEDDING_UNAVAILABLE", 1);
        questionAnswer = () -> { throw new IllegalStateException("provider down"); };
        assertOnlyLexical(scope, revision, question, "QUERY_EMBEDDING_UNAVAILABLE", 1);
        assertOnlyLexical(scope, revision, "someone@example.invalid courierledger reconciles parcel weights every night?",
                "CONTENT_GUARD_BLOCKED", 0);

        jdbc.update("UPDATE retrieval_corpus_generations SET embedding_model = 'other' WHERE project_id = ?",
                scope.projectId());
        assertOnlyLexical(scope, revision, question, "VECTOR_SPACE_MISMATCH", 0);
        jdbc.update("UPDATE retrieval_corpus_generations SET role = 'SUPERSEDED' WHERE project_id = ?",
                scope.projectId());
        assertOnlyLexical(scope, revision, question, "COVERAGE_ABSENT", 0);
    }

    private void assertOnlyLexical(Scope scope, String revision, String question, String reason, int calls) {
        asked.clear();
        RepositoryContext on = pipeline(scope, revision).ask(question);
        assertThat(asked).hasSize(calls);
        assertThat(on.warnings()).anyMatch(value -> value.startsWith("STORY_SEMANTIC_DISCOVERY_OMITTED:" + reason));
        RepositoryContext off = withoutStorySemantic(() -> pipeline(scope, revision).ask(question));
        assertThat(paths(delivered(on, "STORY_DOCUMENT"))).containsExactly(TARGET);
        assertThat(on.evidence()).isEqualTo(off.evidence());
        assertThat(off.warnings()).noneMatch(value -> value.startsWith("STORY_SEMANTIC"));
    }

    @Test
    void anUnclearSearchDeliversNoDiscoveredStoryAndSaysSo() {  // Story 0315: AC-1, AC-4, AC-5, AC-6
        Scope scope = corpus(8, 6);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        index(ENGINEERING_STORY, scope, revision);
        String question = "How does the courierledger reconcile parcel weights?";  // words find the target Story
        String warning = "STORY_DISCOVERY_NO_CLEAR_MATCH";
        StoryDiscoveryPipeline ruled = pipeline(scope, revision).minDistanceGap(0.01);

        RepositoryContext clear = ruled.ask(question);
        assertThat(paths(delivered(clear, "STORY_DOCUMENT"))).containsExactly(TARGET);
        assertThat(clear.evidence()).isEqualTo(pipeline(scope, revision).ask(question).evidence());
        assertThat(clear.warnings()).doesNotContain(warning);

        questionTarget = "in no document";  // no Story is near the question
        RepositoryContext unclear = ruled.ask(question);
        assertThat(delivered(unclear, "STORY_DOCUMENT")).isEmpty();
        assertThat(unclear.warnings()).contains(warning);
        assertThat(ruled.collect(question).storyDiscovery().withheld()).isTrue();
        assertThat(paths(delivered(unclear, "ADR_DOCUMENT")))
                .isEqualTo(paths(delivered(new StoryDiscoveryPipeline(scope.repository(), 0, scope.projectId(),
                        scope.sourceId(), revision, collector).registered(registered).ask(question), "ADR_DOCUMENT")));
        assertThat(paths(delivered(pipeline(scope, revision).ask(question), "STORY_DOCUMENT"))).containsExactly(TARGET);

        EngineeringStory named = registered.get(4);
        RepositoryContext withMain = ruled.ask(question, named, List.of(), List.of());
        assertThat(paths(delivered(withMain, "STORY_DOCUMENT"))).containsExactly(named.getStoryPath());

        questionAnswer = Optional::empty;  // the search could not run: words alone answer, as before
        RepositoryContext omitted = ruled.ask(question);
        assertThat(paths(delivered(omitted, "STORY_DOCUMENT"))).containsExactly(TARGET);
        assertThat(omitted.warnings()).doesNotContain(warning)
                .anyMatch(value -> value.startsWith("STORY_SEMANTIC_DISCOVERY_OMITTED:"));
    }

    @Test
    void theStoryChannelNeverChangesAdrCandidates() {  // AC-5
        Scope scope = corpus(8, 6);
        String revision = commitAndImport(scope);
        index(ADR, scope, revision);
        index(ENGINEERING_STORY, scope, revision);
        questionTarget = "topic adr 2";

        List<String> on = paths(delivered(pipeline(scope, revision).ask(QUESTION), "ADR_DOCUMENT"));
        List<String> off = withoutStorySemantic(() ->
                paths(delivered(pipeline(scope, revision).ask(QUESTION), "ADR_DOCUMENT")));
        var request = RetrievalTestCorpus.request(scope.projectId(), scope.sourceId(), revision, QUESTION);
        var shared = collector.questionVector(request);
        collector.discoverCandidates(ENGINEERING_STORY, request, shared);

        assertThat(on).isNotEmpty();
        assertThat(off).startsWith(on.toArray(String[]::new));
        assertThat(collector.discoverCandidates(ADR, request, shared))
                .isEqualTo(collector.discoverAdrCandidatesWithDiagnostics(request));
    }

    @Test
    void anAlteredChunkIsDroppedAndTheStoryKeepsItsFileText() {  // AC-8
        Scope scope = corpus(8, 1);
        String revision = commitAndImport(scope);
        index(ENGINEERING_STORY, scope, revision);
        jdbc.update("UPDATE retrieval_document_chunks SET chunk_hash = 'altered' WHERE project_id = ?", scope.projectId());

        RepositoryContext context = pipeline(scope, revision).ask(QUESTION);

        assertThat(delivered(context, "STORY_DOCUMENT")).singleElement()
                .satisfies(item -> assertThat(TARGET_TEXT).startsWith(item.content().text().substring(0, 60)));
    }

    @Test
    void anImportUpdatesAnIndexButNeverCreatesOrRebuildsOne() {  // AC-10
        Scope scope = corpus(5, 1);
        String first = commitAndImport(scope);
        publishImport(scope, first);
        drain();
        assertThat(sent).isEmpty();
        assertThat(generations.findCandidate(scope.projectId(), scope.sourceId(), ENGINEERING_STORY)).isEmpty();
        assertThat(explicitStart(scope)).isTrue();

        UUID started = runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), first, true);
        assertThat(explicitStart(scope)).isFalse();
        drain();
        assertThat(active(scope)).isEqualTo(started);

        RetrievalTestCorpus.write(scope.repository(), TARGET, TARGET_TEXT + "\nOne more line.\n");
        String second = commitAndImport(scope);
        sent.clear();
        publishImport(scope, second);
        drain();
        assertThat(sent).hasSize(1).first().asString().contains("One more line.");
        assertThat(active(scope)).isNotEqualTo(started);

        jdbc.update("UPDATE retrieval_corpus_generations SET embedding_model = 'previous' WHERE project_id = ?",
                scope.projectId());
        sent.clear();
        RetrievalTestCorpus.write(scope.repository(), TARGET, TARGET_TEXT);
        String third = commitAndImport(scope);
        publishImport(scope, third);
        drain();
        assertThat(sent).isEmpty();
        assertThat(explicitStart(scope)).isTrue();
        assertThat(runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), third, true)).isNotNull();
    }

    @Test
    void aFailedFirstIndexIsRestartedOnlyByAnExplicitStart() {  // AC-10
        Scope scope = corpus(3, 1);
        String revision = commitAndImport(scope);
        doReturn(Optional.empty()).when(embeddingClient).embed(anyList(), anyString(), any());
        UUID failed = runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), revision, true);
        drain();
        assertThat(generations.findById(failed).orElseThrow().getStatus()).isEqualTo("INCOMPLETE");
        assertThat(explicitStart(scope)).isTrue();

        publishImport(scope, revision);
        assertThat(pending()).isZero();
        assertThat(runService.schedule(ENGINEERING_STORY, scope.projectId(), scope.sourceId(), revision, true))
                .isNotEqualTo(failed);
        assertThat(pending()).isEqualTo(1);
    }

    @Test
    void switchingOffStopsSendingBeforeTheNextDocumentAndKeepsTheIndex() {  // AC-9
        Scope scope = corpus(12, 1);
        String first = commitAndImport(scope);
        index(ENGINEERING_STORY, scope, first);
        UUID before = active(scope);
        for (int number = 1; number <= 12; number++) {
            story(scope, number, "# Story %04d changed%d\n".formatted(number, number));
        }
        String second = commitAndImport(scope);
        sent.clear();
        doAnswer(call -> {
            sent.add(call.<List<String>>getArgument(0).getFirst());
            if (sent.size() == 3) when(policy.indexable()).thenReturn(List.of(ADR));
            return embedding("text");
        }).when(embeddingClient).embed(anyList(), anyString(), any());
        publishImport(scope, second);
        for (int run = 0; run < 6; run++) queue.process();

        assertThat(sent).hasSize(3);
        assertThat(active(scope)).isEqualTo(before);
        assertThat(pending()).isPositive();
    }

    @Test
    void projectsStayIsolatedInTheSearchOfEachCorpus() {  // AC-12
        Scope one = corpus(4, 2);
        Scope two = corpus(4, 2);
        for (Scope scope : List.of(one, two)) {
            String revision = commitAndImport(scope);
            index(ADR, scope, revision);
            index(ENGINEERING_STORY, scope, revision);
        }
        for (Scope scope : List.of(one, two)) {
            String revision = RetrievalTestCorpus.git(scope.repository(), "rev-parse", "HEAD");
            var request = RetrievalTestCorpus.request(scope.projectId(), scope.sourceId(), revision, QUESTION);
            var vector = collector.questionVector(request);
            List<AdrCandidate> stories = collector.discoverCandidates(ENGINEERING_STORY, request, vector).candidates();
            assertThat(stories).isNotEmpty().allSatisfy(hit -> {
                assertThat(ENGINEERING_STORY.documentNumber(hit.path())).isPresent();
                assertThat(hit.sourceId()).isEqualTo(com.hopeful117.devlogai.retrieval.service.RepositoryDocumentInventory
                        .canonicalSourceId(scope.projectId(), scope.sourceId(), hit.path()));
            });
            assertThat(collector.discoverCandidates(ADR, request, vector).candidates())
                    .allSatisfy(hit -> assertThat(ADR.documentNumber(hit.path())).isPresent());
        }
    }

    /**
     * AC-11. With DEVLOG_STORY_CORPUS set to a checkout, uses its real documents and also prints the
     * latency added by the Story semantic channel (AC-14); otherwise builds a corpus of the same size.
     */
    @Test
    void aRealSizeCorpusIsIndexedAndAnUpdateSendsOnlyNewChunks() throws IOException {
        Scope scope = scope();
        String real = System.getenv("DEVLOG_STORY_CORPUS");
        if (real != null) {
            String[] files = RetrievalTestCorpus.git(Path.of(real), "ls-files",
                    "docs/stories", "docs/decisions").split("\n");
            for (String file : files) {
                if (ADR.documentNumber(file).isPresent() || ENGINEERING_STORY.documentNumber(file).isPresent()) {
                    RetrievalTestCorpus.write(scope.repository(), file, Files.readString(Path.of(real, file)));
                }
            }
        } else {
            for (int number = 1; number <= 292; number++) {
                story(scope, number, "# Story %04d\n\n".formatted(number)
                        + ("## Part\n\n" + ("subject" + number + " ").repeat(350) + "\n\n").repeat(number <= 82 ? 3 : 2));
            }
        }
        story(scope, 3, TARGET_TEXT);
        String revision = commitAndImport(scope);
        if (real != null) index(ADR, scope, revision);
        sent.clear();
        UUID generation = index(ENGINEERING_STORY, scope, revision);

        var row = generations.findById(generation).orElseThrow();
        System.out.printf("[STORY-0313] documents=%d chunks=%d calls=%d%n",
                row.getIndexedDocuments(), row.getIndexedChunks(), sent.size());
        assertThat(row.getLastError()).isNull();
        assertThat(active(scope)).isEqualTo(generation);
        assertThat(row.getIndexedDocuments()).isGreaterThanOrEqualTo(292);
        assertThat(row.getIndexedChunks()).isGreaterThanOrEqualTo(660);
        assertThat(sent).hasSizeLessThanOrEqualTo(row.getIndexedChunks());
        assertThat(paths(delivered(pipeline(scope, revision).ask(QUESTION), "STORY_DOCUMENT"))).containsExactly(TARGET);
        if (real != null) printLatency(scope, revision);

        RetrievalTestCorpus.write(scope.repository(), TARGET, TARGET_TEXT + "\nOne more line.\n");
        String next = commitAndImport(scope);
        sent.clear();
        publishImport(scope, next);
        drain();
        assertThat(sent).hasSize(1);
        assertThat(active(scope)).isNotEqualTo(generation);
    }

    private void printLatency(Scope scope, String revision) {
        List<String> questions = List.of("Why is the embedding quota suspended after a provider error?",
                "How are engineering stories registered in the project?", "What does the companion show about freshness?",
                QUESTION, "Which budget limits the documents of a context?");
        StoryDiscoveryPipeline pipeline = pipeline(scope, revision);
        Runnable[] modes = {
                () -> questions.forEach(question -> pipeline.collect(question)),
                () -> withoutStorySemantic(() -> { questions.forEach(question -> pipeline.collect(question)); return null; })};
        for (Runnable mode : modes) for (int warm = 0; warm < 3; warm++) mode.run();
        List<Double> on = new ArrayList<>();
        List<Double> off = new ArrayList<>();
        List<Double> added = new ArrayList<>();
        for (int round = 0; round < 20; round++) {
            for (String question : questions) {
                double without = withoutStorySemantic(() -> millis(() -> pipeline.collect(question)));
                double with = millis(() -> pipeline.collect(question));
                off.add(without);
                on.add(with);
                added.add(with - without);
            }
        }
        for (var series : List.of(java.util.Map.entry("off", off), java.util.Map.entry("on", on),
                java.util.Map.entry("added", added))) {
            Collections.sort(series.getValue());
            int size = series.getValue().size();
            System.out.printf("[STORY-0313] %s n=%d p50=%.1f p95=%.1f max=%.1f ms%n", series.getKey(), size,
                    series.getValue().get(size / 2), series.getValue().get((int) Math.ceil(size * 0.95) - 1),
                    series.getValue().getLast());
        }
    }

    private static double millis(Runnable work) {
        long start = System.nanoTime();
        work.run();
        return (System.nanoTime() - start) / 1e6;
    }

    // --- helpers ---

    private static Optional<EmbeddingResponse> embedding(String text) {
        return Optional.of(new EmbeddingResponse(List.of(RetrievalTestCorpus.vector(text)), MODEL, 1536));
    }

    private <T> T withoutStorySemantic(Supplier<T> work) {
        ReflectionTestUtils.setField(collector, "storySemanticEnabled", false);
        try {
            return work.get();
        } finally {
            ReflectionTestUtils.setField(collector, "storySemanticEnabled", true);
        }
    }

    private StoryDiscoveryPipeline pipeline(Scope scope, String revision) {
        return new StoryDiscoveryPipeline(scope.repository(), 1, scope.projectId(), scope.sourceId(), revision, collector)
                .registered(registered);
    }

    private Scope corpus(int stories, int adrs) {
        Scope scope = scope();
        for (int number = 1; number <= stories; number++) {
            story(scope, number, number == 3 ? TARGET_TEXT
                    : "# Story %04d — Filler\n\n## Objective\n\nsubject%d matter%d.\n".formatted(number, number, number));
        }
        for (int number = 1; number <= adrs; number++) {
            RetrievalTestCorpus.write(scope.repository(), "docs/decisions/ADR-%03d.md".formatted(number),
                    "# ADR-%03d — Unrelated\n\n## Status\n\nAccepted\n\n## Decision\n\ntopic adr %d\n"
                            .formatted(number, number));
        }
        return scope;
    }

    private void story(Scope scope, int number, String text) {
        String path = "docs/stories/%04d-item/story.md".formatted(number);
        RetrievalTestCorpus.write(scope.repository(), path, text);
        if (registered.stream().noneMatch(story -> path.equals(story.getStoryPath()))) {
            registered.add(StoryDiscoveryPipeline.story(
                    number, path, StoryStatus.COMPLETED, Instant.EPOCH.plusSeconds(number)));
        }
    }

    private Scope scope() {
        UUID projectId = UUID.randomUUID();
        UUID sourceId = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, ?, ?, '', 'ACTIVE', now(), now())
                """, projectId, "Hybrid " + projectId, "hybrid-" + projectId);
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

    private String commitAndImport(Scope scope) {
        String revision = RetrievalTestCorpus.commit(scope.repository());
        jdbc.update("UPDATE project_source_freshness SET ingested_revision = ? WHERE source_id = ?",
                revision, scope.sourceId());
        return revision;
    }

    /** What the production import does in its own transaction. */
    private void publishImport(Scope scope, String revision) {
        new TransactionTemplate(transactions).executeWithoutResult(status -> events.publishEvent(
                new RepositoryRevisionIngestedEvent(scope.projectId(), scope.sourceId(), revision)));
    }

    private UUID index(DocumentCorpus corpus, Scope scope, String revision) {
        UUID generation = runService.schedule(corpus, scope.projectId(), scope.sourceId(), revision, false);
        drain();
        return generation;
    }

    private void drain() {
        for (int run = 0; run < 200 && pending() > 0; run++) queue.process();
        assertThat(pending()).isZero();
    }

    private int pending() {
        return jdbc.queryForObject(
                "SELECT count(*) FROM retrieval_indexing_queue WHERE status IN ('PENDING', 'PROCESSING')", Integer.class);
    }

    private UUID active(Scope scope) {
        return generations.findActive(scope.projectId(), scope.sourceId(), ENGINEERING_STORY)
                .orElseThrow().getGenerationId();
    }

    private boolean explicitStart(Scope scope) {
        return runService.explicitStartRequired(ENGINEERING_STORY, scope.projectId(), scope.sourceId());
    }
}
