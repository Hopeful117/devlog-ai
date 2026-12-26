package com.hopeful117.devlogai.retrieval;

import com.hopeful117.devlogai.analysis.context.AnalysisContext;
import com.hopeful117.devlogai.analysis.entity.AnalysisStatus;
import com.hopeful117.devlogai.analysis.entity.AnalysisType;
import com.hopeful117.devlogai.intent.model.InsightType;
import com.hopeful117.devlogai.intent.model.IntentDefinition;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.repositorycontext.ContextRequest;
import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryRevisionScope;
import com.hopeful117.devlogai.repositorycontext.intelligence.ContextPlan;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

/** Real Git repositories and deterministic vectors for retrieval tests; no provider is involved. */
public final class RetrievalTestCorpus {

    private RetrievalTestCorpus() {
    }

    /** A workspace mirror at {@code root/sourceId}, as the production Git reader expects it. */
    public static Path repository(Path root, UUID sourceId) {
        Path repository = root.resolve(sourceId.toString());
        try {
            Files.createDirectories(repository);
        } catch (IOException failure) {
            throw new IllegalStateException(failure);
        }
        git(repository, "init", "-q", "-b", "main");
        return repository;
    }

    public static void write(Path repository, String path, String content) {
        try {
            Path target = repository.resolve(path);
            Files.createDirectories(target.getParent());
            Files.writeString(target, content);
        } catch (IOException failure) {
            throw new IllegalStateException(failure);
        }
    }

    public static String commit(Path repository) {
        git(repository, "add", "-A");
        git(repository, "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "test");
        return git(repository, "rev-parse", "HEAD");
    }

    public static String git(Path repository, String... arguments) {
        List<String> command = new ArrayList<>(List.of("git", "-C", repository.toString()));
        command.addAll(List.of(arguments));
        try {
            Process process = new ProcessBuilder(command).redirectErrorStream(true).start();
            String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8).trim();
            if (process.waitFor() != 0) throw new IllegalStateException(output);
            return output;
        } catch (IOException failure) {
            throw new IllegalStateException(failure);
        } catch (InterruptedException failure) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(failure);
        }
    }

    /** Bag-of-words vector: similar texts are close, equal texts are identical. */
    public static float[] vector(String text) {
        double[] counts = new double[1536];
        for (String word : text.toLowerCase(Locale.ROOT).split("[^a-z0-9]+")) {
            if (word.length() > 2) counts[Math.floorMod(word.hashCode() * 31, 1536)]++;
        }
        double norm = Math.sqrt(java.util.Arrays.stream(counts).map(value -> value * value).sum());
        float[] vector = new float[1536];
        if (norm == 0) {
            vector[0] = 1f;
            return vector;
        }
        for (int index = 0; index < vector.length; index++) vector[index] = (float) (counts[index] / norm);
        return vector;
    }

    public static ContextRequest request(UUID projectId, UUID sourceId, String revision, String question) {
        AnalysisContext analysisContext = new AnalysisContext(
                new AnalysisContext.ProjectSnapshot(projectId, "Test Project", "test-project", "A test project",
                        ProjectStatus.ACTIVE),
                new AnalysisContext.AnalysisSnapshot(UUID.randomUUID(), AnalysisType.ARCHITECTURE_REVIEW,
                        "test-intent", "v1", AnalysisStatus.IN_PROGRESS, Instant.now(), null, Instant.EPOCH),
                null, List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of(), List.of());
        IntentDefinition intent = new IntentDefinition("test-intent", "v1", "objective",
                List.of(InsightType.ARCHITECTURE_DESCRIPTION), List.of("grounded"), Map.of("type", "object"),
                "test-prompt", List.of("architecture-v1"));
        return new ContextRequest(analysisContext, intent, null, List.of(),
                new ContextPlan("test-v1", List.of(), Map.of(), List.of(), 1, List.of()),
                new RepositoryContext.ContextBudget(20, 500, 10, 2000),
                new RepositoryRevisionScope(projectId, sourceId, revision, null,
                        RepositoryRevisionScope.SOURCE_ANALYSIS_TARGET), question);
    }
}
