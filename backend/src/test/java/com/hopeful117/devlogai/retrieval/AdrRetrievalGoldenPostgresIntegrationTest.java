package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.retrieval.client.EmbeddingClient;
import com.hopeful117.devlogai.retrieval.client.dto.EmbeddingResponse;
import com.hopeful117.devlogai.retrieval.collector.SemanticRetrievalContextCollector;
import com.hopeful117.devlogai.retrieval.job.RetrievalIndexingQueueProcessor;
import com.hopeful117.devlogai.retrieval.service.CorpusIndexingRunService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.within;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

/**
 * Story 0312 AC-9: ADR candidates, order and distances of the whole pipeline (Git, queue, chunks,
 * pgvector). The golden file was recorded with the code that precedes the Story.
 *
 * <p>With {@code DEVLOG_GOLDEN_CORPUS} (a directory holding {@code docs/decisions}) and
 * {@code DEVLOG_GOLDEN_OUTPUT}, the same run is dumped for a real corpus instead of being compared.
 */
@SpringBootTest(properties = {
        "devlog.retrieval.embedding.space.provider=legacy",
        "devlog.retrieval.embedding.space.resolved-model=text-embedding-3-small",
        "devlog.retrieval.embedding.space.profile=default-v1",
        "devlog.retrieval.adr-indexing.enabled=true",
        "devlog.retrieval.adr-semantic.enabled=true",
        "devlog.retrieval.semantic.max-distance=0.95",
        "devlog.retrieval.queue.initial-delay-ms=3600000"
})
@Testcontainers
class AdrRetrievalGoldenPostgresIntegrationTest {

    private static final String MODEL = "text-embedding-3-small";
    private static final Path GOLDEN = Path.of("src/test/resources/retrieval-golden/adr-candidates-v1.txt");
    private static final List<String> QUESTIONS = List.of(
            "How is the vector space identity isolated between providers?",
            "Which component validates proposals before trusted knowledge is persisted?",
            "quota suspension and retry of the indexing queue",
            "bounded context budget and evidence ranking",
            "database migration history and rollback");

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
    @Autowired private JdbcTemplate jdbc;
    @MockitoBean private EmbeddingClient embeddingClient;

    @Test
    void adrCandidatesOrderAndDistancesMatchTheRecordedReference() throws IOException {
        when(embeddingClient.embed(anyList(), anyString(), any())).thenAnswer(call -> {
            List<String> texts = call.getArgument(0);
            return Optional.of(new EmbeddingResponse(
                    List.of(RetrievalTestCorpus.vector(texts.getFirst())), MODEL, 1536));
        });
        UUID projectId = UUID.fromString("00000000-0000-4000-8000-000000000312");
        UUID sourceId = UUID.fromString("00000000-0000-4000-8000-000000000313");
        Path repository = RetrievalTestCorpus.repository(workspace, sourceId);
        String external = System.getenv("DEVLOG_GOLDEN_CORPUS");
        if (external == null) writeSyntheticAdrs(repository); else copyAdrs(Path.of(external), repository);
        String revision = RetrievalTestCorpus.commit(repository);
        insertScope(projectId, sourceId, revision);

        assertThat(runService.schedule(projectId, sourceId, revision, false)).isNotNull();
        for (int run = 0; run < 60 && pendingJobs() > 0; run++) queue.process();
        assertThat(pendingJobs()).isZero();

        List<String> actual = new ArrayList<>();
        actual.add("chunks|" + jdbc.queryForObject("SELECT count(*) FROM retrieval_document_chunks", Integer.class));
        for (String question : QUESTIONS) {
            var discovery = collector.discoverAdrCandidatesWithDiagnostics(
                    RetrievalTestCorpus.request(projectId, sourceId, revision, question));
            assertThat(discovery.omission()).isNull();
            for (var candidate : discovery.candidates()) {
                actual.add(question + "|" + candidate.path() + "|"
                        + candidate.chunks().stream().map(hit -> hit.ordinal() + ":" + hit.chunkHash()).toList()
                        + "|" + String.format(Locale.ROOT, "%.9f", candidate.distance()));
            }
        }
        String output = System.getenv("DEVLOG_GOLDEN_OUTPUT");
        if (output != null) {
            Files.write(Path.of(output), actual);
            return;
        }
        List<String> expected = Files.readAllLines(GOLDEN);
        assertThat(actual).hasSameSizeAs(expected);
        assertThat(actual.stream().map(AdrRetrievalGoldenPostgresIntegrationTest::identity).toList())
                .isEqualTo(expected.stream().map(AdrRetrievalGoldenPostgresIntegrationTest::identity).toList());
        for (int line = 1; line < expected.size(); line++) {
            assertThat(distance(actual.get(line))).isCloseTo(distance(expected.get(line)), within(1e-6));
        }
    }

    private static String identity(String line) {
        return line.startsWith("chunks|") ? line : line.substring(0, line.lastIndexOf('|'));
    }

    private static double distance(String line) {
        return Double.parseDouble(line.substring(line.lastIndexOf('|') + 1));
    }

    private int pendingJobs() {
        return jdbc.queryForObject(
                "SELECT count(*) FROM retrieval_indexing_queue WHERE status IN ('PENDING', 'PROCESSING')",
                Integer.class);
    }

    private void insertScope(UUID projectId, UUID sourceId, String revision) {
        jdbc.update("""
                INSERT INTO projects (id, name, slug, description, status, created_at, updated_at)
                VALUES (?, 'Golden', 'golden', '', 'ACTIVE', now(), now())
                """, projectId);
        jdbc.update("""
                INSERT INTO sources (id, project_id, type, name, repository_url, active, created_at, updated_at)
                VALUES (?, ?, 'GIT_REPOSITORY', 'golden', 'https://example.invalid/repo.git', TRUE, now(), now())
                """, sourceId, projectId);
        jdbc.update("""
                INSERT INTO project_source_freshness
                    (id, project_id, source_id, status, guidance, requested_revision,
                     current_revision, checked_at, ingested_revision)
                VALUES (?, ?, ?, 'CURRENT', 'REFRESH_NOT_NEEDED', 'origin/main', ?, now(), ?)
                """, UUID.randomUUID(), projectId, sourceId, revision, revision);
    }

    private static void copyAdrs(Path corpus, Path repository) throws IOException {
        try (var files = Files.list(corpus.resolve("docs/decisions"))) {
            for (Path file : files.filter(path -> path.getFileName().toString().matches("ADR-\\d{3,}\\.md"))
                    .sorted().toList()) {
                RetrievalTestCorpus.write(repository, "docs/decisions/" + file.getFileName(), Files.readString(file));
            }
        }
    }

    private static void writeSyntheticAdrs(Path repository) {
        String[] topics = {"vector space identity isolated provider", "trusted knowledge proposals validates human",
                "quota suspension retry queue indexing", "context budget evidence ranking bounded",
                "database migration history rollback flyway", "component persisted boundary contract",
                "gateway authentication token principal", "repository revision commit freshness"};
        for (int number = 1; number <= 24; number++) {
            String main = topics[number % topics.length];
            String other = topics[(number * 5 + 3) % topics.length];
            String document = "# ADR-%03d %s\n\n## Status\n\nAccepted\n\n## Context\n\n%s\n\n## Decision\n\n%s\n"
                    .formatted(number, main, (main + " item" + number + " ").repeat(8 + number * 3),
                            (other + " choice" + number + " ").repeat(40 + number * 2));
            RetrievalTestCorpus.write(repository, "docs/decisions/ADR-%03d.md".formatted(number), document);
        }
        RetrievalTestCorpus.write(repository, "docs/decisions/README.md", "ignored");
    }
}
