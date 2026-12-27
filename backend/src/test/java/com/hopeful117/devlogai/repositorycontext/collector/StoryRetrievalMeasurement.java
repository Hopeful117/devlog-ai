package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.repositorycontext.DocumentCorpus;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace;
import com.hopeful117.devlogai.retrieval.activation.EmbeddingConfigurationClient;
import com.hopeful117.devlogai.retrieval.chunking.AdrIndexingPlanService;
import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.RestEmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingRole;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.config.EmbeddingClientProperties;
import com.hopeful117.devlogai.retrieval.guard.OutboundEmbeddingContentGuard;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaResumeReason;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaScopeService;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaState;
import com.hopeful117.devlogai.retrieval.quota.EmbeddingQuotaSuspendedException;
import com.hopeful117.devlogai.retrieval.repository.RetrievalCorpusGenerationRepository;
import com.hopeful117.devlogai.retrieval.repository.RetrievalIndexingQueueRepository;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.stream.StreamSupport;

import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ADR;
import static com.hopeful117.devlogai.repositorycontext.DocumentCorpus.ENGINEERING_STORY;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.delivered;
import static org.assertj.core.api.Assertions.assertThat;

/**
 * Story 0314 measurement: a real index in a throwaway PostgreSQL, the production embedding client and
 * the production search. Not part of the test suite (the class name is outside the surefire patterns).
 * It is driven by {@code ai-engine/evaluations/story_retrieval_run_live.py}, which documents the variables.
 *
 * <p>Steps, in {@code STORY_0314_STEPS}: PLAN counts the calls without making any; INDEX and QUESTIONS
 * make them, wait out a quota suspension and can be restarted; REPLAY (Story 0311, words only) and
 * MEASURE make none; RESUME authorizes the single manual quota probe. Results are content-free: identifiers, ranks, distances and counts.
 *
 * <p>Story 0315 reuses it with Stories only ({@code STORY_0314_CORPORA}) and the step MEASURE_GAP.
 */
@EnabledIfEnvironmentVariable(named = "STORY_0314_STEPS", matches = ".+")
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.default-model=gemini-embedding-2",
        "devlog.retrieval.embedding.space.provider=gemini",
        "devlog.retrieval.embedding.space.resolved-model=models/gemini-embedding-2",
        "devlog.retrieval.embedding.space.profile=asymmetric-search-text-v1",
        "devlog.retrieval.embedding.quota.provider=gemini",
        "devlog.retrieval.embedding.quota.scope-id=story-0314",
        "devlog.retrieval.adr-semantic.enabled=true",
        "devlog.retrieval.story-semantic.enabled=true",
        "devlog.retrieval.story-indexing.enabled=true",
        "devlog.retrieval.semantic.enabled=false",
        "devlog.retrieval.queue.initial-delay-ms=2000000000"
})
class StoryRetrievalMeasurement {
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final int LATENCY_ROUNDS = 5;
    private static final int DOCUMENT_CHARACTERS = 12_000;
    private static final int CONTEXT_TOKENS = 6_000;
    private static final List<String> FROZEN_SETTINGS = List.of(
            "devlog.retrieval.semantic.max-results", "devlog.retrieval.semantic.max-distance",
            "devlog.retrieval.fusion.k", "devlog.retrieval.fusion.lexical-depth",
            "devlog.retrieval.fusion.semantic-floor-distance", "devlog.retrieval.adr-lexical.min-term-coverage",
            "devlog.retrieval.adr-fusion.lexical-weight", "devlog.retrieval.adr-fusion.semantic-weight",
            "devlog.retrieval.adr-excerpt.enabled", "devlog.retrieval.adr-excerpt.near-tie-distance",
            "devlog.retrieval.story-fusion.semantic-first-distance", "devlog.retrieval.story-lexical.max-discovered",
            "devlog.retrieval.embedding.default-model", "devlog.retrieval.embedding.space.profile");

    /** adrSemantic, storySemantic, Story slots. WORDS_0311 replays Story 0311, which had no ADR index. */
    private enum Condition {
        WORDS_0311(false, false, List.of(0, 1, 2)), OFF(true, false, List.of(0)),
        WORDS(true, false, List.of(1, 2)), WORDS_AND_SEMANTICS(true, true, List.of(1, 2)),
        // Story 0315: no ADR index, one Story per question, and the minimum gap in the last condition.
        GAP_NO_STORY(false, false, List.of(0)), GAP_WORDS(false, false, List.of(1)),
        GAP_OFF(false, true, List.of(1)), GAP_ON(false, true, List.of(1), 0.01);

        private final boolean adrSemantic;
        private final boolean storySemantic;
        private final List<Integer> slots;
        private final double minDistanceGap;

        Condition(boolean adrSemantic, boolean storySemantic, List<Integer> slots) {
            this(adrSemantic, storySemantic, slots, 0);
        }

        Condition(boolean adrSemantic, boolean storySemantic, List<Integer> slots, double minDistanceGap) {
            this.adrSemantic = adrSemantic;
            this.storySemantic = storySemantic;
            this.slots = slots;
            this.minDistanceGap = minDistanceGap;
        }
    }

    @TestConfiguration
    static class Client {
        @Bean
        @Primary
        MeasuringEmbeddingClient measuringEmbeddingClient(RestEmbeddingClient production) {
            return new MeasuringEmbeddingClient(production, run().resolve("question-vectors.json"),
                    number("STORY_0314_TOKENS_PER_MINUTE", 25_000), number("STORY_0314_HALT_AFTER_CALLS", 0));
        }
    }

    @DynamicPropertySource
    static void localServices(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", () -> System.getenv("STORY_0314_DB_URL"));
        registry.add("ai-engine.base-url", () -> System.getenv("STORY_0314_ENGINE_URL"));
        registry.add("collection.workspace-root", () -> run().resolve("workspace").toString());
    }

    @Autowired private MeasuringEmbeddingClient client;
    @Autowired private EmbeddingClient injected;
    @Autowired private EmbeddingClientProperties embedding;
    @Autowired private EmbeddingConfigurationClient engineConfiguration;
    @Autowired private EmbeddingQuotaScopeService quota;
    @Autowired private AdrIndexingPlanService plans;
    @Autowired private CorpusIndexingRunService runs;
    @Autowired private RetrievalIndexingQueueProcessor queue;
    @Autowired private RetrievalIndexingQueueRepository queueEntries;
    @Autowired private RetrievalCorpusGenerationRepository generations;
    @Autowired private SemanticRetrievalContextCollector collector;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private Environment environment;

    private final UUID projectId = UUID.nameUUIDFromBytes("project".getBytes());
    private final UUID sourceId = UUID.nameUUIDFromBytes("source".getBytes());
    private final String revision = System.getenv("STORY_0314_REVISION");
    private final Path root = run().resolve("workspace").resolve(sourceId.toString());

    @Test
    void run_steps() throws Exception {
        assertThat(injected).isSameAs(client);
        for (String step : System.getenv("STORY_0314_STEPS").split(",")) {
            switch (step) {
                case "PLAN" -> plan();
                case "INDEX" -> index();
                case "QUESTIONS" -> questions();
                case "REPLAY" -> measure("replay.json", List.of(Condition.WORDS_0311));
                case "MEASURE" -> measure("results.json",
                        List.of(Condition.OFF, Condition.WORDS, Condition.WORDS_AND_SEMANTICS));
                case "MEASURE_GAP" -> measure("results.json",
                        List.of(Condition.GAP_NO_STORY, Condition.GAP_WORDS, Condition.GAP_OFF, Condition.GAP_ON));
                case "RESUME" -> quota.authorizeManualResume(
                        new AuthenticatedPrincipal("story-0314-measurement", PrincipalKind.AI_AGENT, "LOCAL"),
                        EmbeddingQuotaResumeReason.PROVIDER_STATUS_CONFIRMED, true);
                default -> throw new IllegalArgumentException(step);
            }
        }
    }

    private void plan() throws IOException {
        insertProject();
        Map<String, Object> output = new LinkedHashMap<>();
        output.put("engine", engineConfiguration.describe().orElseThrow());
        for (DocumentCorpus corpus : corpora()) {
            output.put(corpus.name(), plans.planFor(corpus, projectId, sourceId, revision));
        }
        List<JsonNode> questions = questionSets();
        assertThat(questions).noneMatch(question -> OutboundEmbeddingContentGuard.blocks(text(question)));
        output.put("questions", questions.stream().map(StoryRetrievalMeasurement::text).distinct().count());
        write("plan.json", output);
    }

    private void index() throws IOException {
        // One worker only: whatever is still claimed belongs to a process that has died.
        queueEntries.releaseExpiredClaims(Instant.now());
        boolean retryFailed = Boolean.parseBoolean(System.getenv("STORY_0314_RETRY_FAILED"));
        Map<String, Object> output = new LinkedHashMap<>();
        for (DocumentCorpus corpus : corpora()) {
            if (generations.findActive(projectId, sourceId, corpus).isEmpty()) {
                runs.schedule(corpus, projectId, sourceId, revision, retryFailed);
                drain();
            }
            var active = generations.findActive(projectId, sourceId, corpus)
                    .orElseThrow(() -> new IllegalStateException(corpus + " index is incomplete"));
            assertThat(active.getTargetRevision()).isEqualTo(revision);
            output.put(corpus.name(), Map.of("documents", active.getIndexedDocuments(),
                    "chunks", active.getIndexedChunks(), "status", active.getStatus()));
        }
        write("index.json", output);
    }

    private void drain() {
        int retries = 0;
        while (true) {
            Integer pending = jdbc.queryForObject("""
                    SELECT count(*) FROM retrieval_indexing_queue WHERE status IN ('PENDING', 'PROCESSING')
                    """, Integer.class);
            if (pending == null || pending == 0) return;
            waitForQuota();
            queue.process();
            Integer attempts = jdbc.queryForObject(
                    "SELECT coalesce(sum(attempts), 0) FROM retrieval_indexing_queue", Integer.class);
            if (attempts != null && attempts > retries) {  // a transient failure: the queue gives up after three
                retries = attempts;
                MeasuringEmbeddingClient.pause(20_000);
            }
        }
    }

    /** Waits for a short suspension and stops on a long one: the step is then started again later. */
    private void waitForQuota() {
        var status = quota.status();
        if (status.state() == EmbeddingQuotaState.AVAILABLE || status.manualResumeAuthorized()) return;
        if (status.eligibleAfter() == null) {
            throw new IllegalStateException("Quota suspended until a manual resume (step RESUME)");
        }
        Duration wait = Duration.between(Instant.now(), status.eligibleAfter());
        if (wait.compareTo(Duration.ofMinutes(15)) > 0) {
            throw new IllegalStateException("Quota suspended until " + status.eligibleAfter() + "; start this step again then");
        }
        System.out.printf("[STORY-0314] quota suspended, waiting %d ms%n", Math.max(0, wait.toMillis()));
        if (wait.isPositive()) MeasuringEmbeddingClient.pause(wait.toMillis() + 100);
    }

    private void questions() throws IOException {
        List<String> texts = questionSets().stream().map(StoryRetrievalMeasurement::text).distinct().toList();
        for (String text : texts) {
            assertThat(OutboundEmbeddingContentGuard.blocks(text)).isFalse();
            for (int attempt = 0; !client.knows(text); attempt++) {
                if (attempt == 5) throw new IllegalStateException("No vector for a question after five attempts");
                waitForQuota();
                try {
                    if (client.embed(List.of(text), embedding.defaultModel(), EmbeddingRole.QUERY).isEmpty()) {
                        MeasuringEmbeddingClient.pause(20_000);
                    }
                } catch (EmbeddingQuotaSuspendedException suspended) {
                    // The next round waits, or stops when the suspension is long.
                }
            }
        }
        write("questions.json", Map.of("vectors", texts.size()));
    }

    private void measure(String file, List<Condition> conditions) throws IOException {
        client.freeze();
        List<JsonNode> questions = questionSets();
        boolean semantic = conditions.stream().anyMatch(condition -> condition.storySemantic);
        assertThat(questions).allMatch(question -> !semantic || client.knows(text(question)));
        JsonNode fixture = JSON.readTree(Path.of(System.getenv("STORY_0314_FIXTURE")).toFile());
        List<EngineeringStory> registry = new ArrayList<>();
        for (JsonNode story : fixture.get("stories")) {
            registry.add(StoryDiscoveryPipeline.story(story.get("storyNumber").asInt(), story.get("title").asText(),
                    story.get("storyPath").asText(), StoryStatus.valueOf(story.get("status").asText()),
                    Instant.parse(story.get("createdAt").asText())));
        }
        Map<String, List<String>> anchors = new HashMap<>();
        String passageFile = System.getenv("STORY_0314_PASSAGES");
        if (passageFile != null) {
            for (JsonNode entry : JSON.readTree(Path.of(passageFile).toFile()).get("questions")) {
                anchors.put(entry.get("questionId").asText(), entry.get("passages").valueStream()
                        .map(passage -> plain(passage.get("anchor").asText())).toList());
            }
        }

        Map<String, Object> results = new LinkedHashMap<>();
        for (Condition condition : conditions) {
            List<Map<String, Object>> rows = new ArrayList<>();
            for (int slots : condition.slots) {
                StoryDiscoveryPipeline pipeline = pipeline(slots, registry).minDistanceGap(condition.minDistanceGap);
                List<RepositoryEvidence> commits = StoryDiscoveryMeasurement.commits(pipeline, fixture);
                rows.addAll(under(condition, () -> questions.parallelStream()
                        .map(question -> row(pipeline, commits, slots, question, anchors)).toList()));
            }
            results.put(condition.name(), rows);
        }
        Map<String, Object> output = new LinkedHashMap<>();
        output.put("corpusRevision", revision);
        Map<String, String> settings = new LinkedHashMap<>();
        FROZEN_SETTINGS.forEach(name -> settings.put(name, environment.getProperty(name)));
        output.put("settings", settings);
        if (semantic) output.put("latency", latency(questions.stream()
                .filter(question -> question.path("expectedStoryPaths").size() > 0).toList(), registry,
                conditions.getFirst(), conditions.get(1), conditions.getLast()));
        output.put("minDistanceGap", conditions.getLast().minDistanceGap);
        output.put("results", results);
        write(file, output);
    }

    private Map<String, Object> row(StoryDiscoveryPipeline pipeline, List<RepositoryEvidence> commits, int slots,
                                    JsonNode question, Map<String, List<String>> anchors) {
        client.takeQuestionRequests();
        RepositoryContext context = pipeline.ask(text(question), null, List.of(), commits);
        int questionVectors = client.takeQuestionRequests();
        // Production stops parsing a Java file after 500 ms. Asked again rather than recording a result
        // that depends on the speed of this machine.
        for (int attempt = 0; hitTheParseDeadline(context); attempt++) {
            if (attempt == 5) throw new IllegalStateException("This machine is too busy to measure");
            context = pipeline.ask(text(question), null, List.of(), commits);
        }
        StoryDiscoveryTrace trace = pipeline.collect(text(question)).storyDiscovery();
        Map<String, Object> row = StoryDiscoveryMeasurement.row(context, trace, slots, question);
        row.remove("contextDigest");
        row.put("questionVectors", questionVectors);
        row.put("omissions", context.warnings().stream()
                .filter(warning -> warning.contains("_SEMANTIC_DISCOVERY_OMITTED:")).toList());

        List<RepositoryEvidence> documents = context.evidence().stream()
                .filter(item -> item.kind().endsWith("_DOCUMENT") && item.content() != null
                        && item.content().text() != null).toList();
        row.put("withinLimits", context.usedTokens() <= CONTEXT_TOKENS
                && documents.stream().mapToInt(item -> item.content().text().length()).sum() <= DOCUMENT_CHARACTERS);
        row.put("provenanceVerified", delivered(context, "STORY_DOCUMENT").stream().allMatch(this::comesFromItsFile));

        List<String> expected = StreamSupport.stream(question.path("expectedStoryPaths").spliterator(), false)
                .map(JsonNode::asText).toList();
        if (trace != null && trace.semantic() != null) {
            row.put("semanticTop", trace.semantic().stream().limit(3)
                    .map(hit -> Map.of("path", hit.path(), "distance", hit.distance())).toList());
            row.put("semanticFirst", trace.semanticFirst());
            row.put("expectedSemantic", expected.stream().map(path -> {
                List<String> paths = trace.semantic().stream().map(hit -> hit.path()).toList();
                int rank = paths.indexOf(path) + 1;
                return rank == 0 ? Map.of("rank", 0)
                        : Map.of("rank", rank, "distance", trace.semantic().get(rank - 1).distance());
            }).toList());
        }
        if (trace != null && trace.withheld() != null) {
            row.put("withheld", trace.withheld());
            row.put("distanceGap", trace.distanceGap());
            row.put("warned", context.warnings().contains(StoryLexicalDiscovery.WARNING_NO_CLEAR_MATCH));
        }
        List<String> passages = anchors.get(question.get("id").asText());
        if (!expected.isEmpty() && passages != null && question.get("corpusId").asText().contains("story-03")) {
            row.put("passageDelivered", delivered(context, "STORY_DOCUMENT").stream()
                    .filter(item -> expected.contains(item.provenance().originatingFile()))
                    .map(item -> plain(item.content().text()))
                    .anyMatch(text -> passages.stream().anyMatch(text::contains)));
        }
        return row;
    }

    private static boolean hitTheParseDeadline(RepositoryContext context) {
        return context.evidence().stream().anyMatch(item -> item.symbols() != null
                && ("PARSE_TIMEOUT".equals(item.symbols().reason())
                || "SYMBOL_TOTAL_DURATION_LIMIT".equals(item.symbols().reason())));
    }

    /** Pinned to the measured revision, and every announced range is found word for word in the text. */
    private boolean comesFromItsFile(RepositoryEvidence item) {
        if (!revision.equals(item.content().revision())) return false;
        try {
            String file = Files.readString(root.resolve(item.provenance().originatingFile()));
            for (String range : item.extractionMetadata().get("deliveredCharacterRanges").split(",")) {
                String[] bounds = range.split("-");
                String slice = file.substring(Integer.parseInt(bounds[0]), Integer.parseInt(bounds[1])).strip();
                if (!item.content().text().contains(slice)) return false;
            }
            return true;
        } catch (IOException unreadable) {
            return false;
        }
    }

    /** Document collection alone, with known question vectors: Story search on, against none and against words. */
    private Map<String, Object> latency(List<JsonNode> questions, List<EngineeringStory> registry,
                                        Condition withoutStories, Condition wordsOnly, Condition complete) {
        StoryDiscoveryPipeline off = pipeline(0, registry);
        StoryDiscoveryPipeline on = pipeline(1, registry).minDistanceGap(complete.minDistanceGap);
        List<Double> overNone = new ArrayList<>();
        List<Double> overWords = new ArrayList<>();
        for (int warm = 0; warm < 2; warm++) {
            under(complete, () -> {
                questions.forEach(question -> { off.collect(text(question)); on.collect(text(question)); });
                return null;
            });
        }
        for (JsonNode question : questions) {
            List<Double> none = new ArrayList<>();
            List<Double> words = new ArrayList<>();
            List<Double> both = new ArrayList<>();
            for (int round = 0; round < LATENCY_ROUNDS; round++) {
                none.add(under(withoutStories, () -> StoryDiscoveryMeasurement.millis(off, text(question))));
                words.add(under(wordsOnly, () -> StoryDiscoveryMeasurement.millis(on, text(question))));
                both.add(under(complete, () -> StoryDiscoveryMeasurement.millis(on, text(question))));
            }
            double base = StoryDiscoveryMeasurement.median(both);
            overNone.add(base - StoryDiscoveryMeasurement.median(none));
            overWords.add(base - StoryDiscoveryMeasurement.median(words));
        }
        return Map.of("addedOverNoStorySearch", spread(overNone), "addedOverWords", spread(overWords));
    }

    private static Map<String, Double> spread(List<Double> values) {
        List<Double> sorted = values.stream().sorted().toList();
        return Map.of("p50Ms", sorted.get(sorted.size() / 2),
                "p95Ms", sorted.get((int) Math.ceil(sorted.size() * 0.95) - 1), "maxMs", sorted.getLast());
    }

    private <T> T under(Condition condition, java.util.function.Supplier<T> work) {
        ReflectionTestUtils.setField(collector, "adrSemanticEnabled", condition.adrSemantic);
        ReflectionTestUtils.setField(collector, "storySemanticEnabled", condition.storySemantic);
        try {
            return work.get();
        } finally {
            ReflectionTestUtils.setField(collector, "adrSemanticEnabled", true);
            ReflectionTestUtils.setField(collector, "storySemanticEnabled", true);
        }
    }

    private StoryDiscoveryPipeline pipeline(int slots, List<EngineeringStory> registry) {
        return new StoryDiscoveryPipeline(root, slots, projectId, sourceId, revision, collector).registered(registry);
    }

    private void insertProject() {
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, 'Story 0314', 'story-0314', '', 'ACTIVE', now(), now()) ON CONFLICT DO NOTHING
                """, projectId);
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'measurement', 'https://example.invalid/repo.git', TRUE, now(), now())
                ON CONFLICT DO NOTHING
                """, sourceId, projectId);
        jdbc.update("""
                INSERT INTO project_source_freshness (id, project_id, source_id, status, guidance, requested_revision,
                                                      current_revision, ingested_revision, checked_at)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, ?, now()) ON CONFLICT DO NOTHING
                """, UUID.nameUUIDFromBytes("freshness".getBytes()), projectId, sourceId, revision, revision);
    }

    private static List<DocumentCorpus> corpora() {
        String names = System.getenv("STORY_0314_CORPORA");
        return names == null ? List.of(ADR, ENGINEERING_STORY)
                : java.util.Arrays.stream(names.split(",")).map(DocumentCorpus::valueOf).toList();
    }

    private static List<JsonNode> questionSets() {
        List<JsonNode> questions = new ArrayList<>();
        for (String manifest : System.getenv("STORY_0314_MANIFESTS").split(",")) {
            JsonNode corpus = JSON.readTree(Path.of(manifest).toFile());
            for (JsonNode question : corpus.get("questions")) {
                ((ObjectNode) question).put("corpusId", corpus.get("corpusId").asText());
                questions.add(question);
            }
        }
        return questions;
    }

    private static String text(JsonNode question) {
        return question.get("question").asText();
    }

    private static String plain(String text) {
        return text.replaceAll("\\s+", " ").strip();
    }

    private static Path run() {
        return Path.of(System.getenv("STORY_0314_RUN"));
    }

    private static int number(String variable, int fallback) {
        String value = System.getenv(variable);
        return value == null || value.isBlank() ? fallback : Integer.parseInt(value);
    }

    private static void write(String name, Object value) throws IOException {
        Files.writeString(run().resolve(name), JSON.writerWithDefaultPrettyPrinter().writeValueAsString(value) + "\n");
    }
}
