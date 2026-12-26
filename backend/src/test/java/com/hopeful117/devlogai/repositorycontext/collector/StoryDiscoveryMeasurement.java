package com.hopeful117.devlogai.repositorycontext.collector;

import com.hopeful117.devlogai.repositorycontext.RepositoryContext;
import com.hopeful117.devlogai.repositorycontext.RepositoryContextLayer;
import com.hopeful117.devlogai.repositorycontext.RepositoryEvidence;
import com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace;
import com.hopeful117.devlogai.story.entity.EngineeringStory;
import com.hopeful117.devlogai.story.entity.StoryStatus;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.StreamSupport;

import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.delivered;
import static com.hopeful117.devlogai.repositorycontext.collector.StoryDiscoveryPipeline.paths;

/**
 * Story 0311 local measurement: no provider, no database. Not part of the test suite (the class name
 * is outside the surefire patterns); run it with {@code -Dtest=StoryDiscoveryMeasurement}.
 *
 * <ul>
 *   <li>{@code STORY_0311_CORPUS}: checkout of the corpus revision</li>
 *   <li>{@code STORY_0311_MANIFESTS}: comma-separated question manifests</li>
 *   <li>{@code STORY_0311_FIXTURE}: registry and commit fixture</li>
 *   <li>{@code STORY_0311_SPLIT}: MAIN or HELD_OUT; manifests without a split are always used</li>
 *   <li>{@code STORY_0311_OUTPUT}: result file, content-free</li>
 * </ul>
 */
@EnabledIfEnvironmentVariable(named = "STORY_0311_CORPUS", matches = ".+")
class StoryDiscoveryMeasurement {
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final int LATENCY_ROUNDS = 5;

    @Test
    void measure() throws Exception {
        Path root = Path.of(System.getenv("STORY_0311_CORPUS"));
        String split = System.getenv("STORY_0311_SPLIT");
        JsonNode fixture = JSON.readTree(Path.of(System.getenv("STORY_0311_FIXTURE")).toFile());
        List<EngineeringStory> registry = new ArrayList<>();
        for (JsonNode story : fixture.get("stories")) {
            registry.add(StoryDiscoveryPipeline.story(story.get("storyNumber").asInt(), story.get("title").asText(),
                    story.get("storyPath").asText(), StoryStatus.valueOf(story.get("status").asText()),
                    Instant.parse(story.get("createdAt").asText())));
        }
        List<JsonNode> questions = new ArrayList<>();
        for (String manifest : System.getenv("STORY_0311_MANIFESTS").split(",")) {
            JsonNode corpus = JSON.readTree(Path.of(manifest).toFile());
            for (JsonNode question : corpus.get("questions")) {
                if (question.has("split") && !question.get("split").asText().equals(split)) continue;
                ((tools.jackson.databind.node.ObjectNode) question).put("corpusId", corpus.get("corpusId").asText());
                questions.add(question);
            }
        }

        List<Map<String, Object>> rows = new ArrayList<>();
        for (int max = 0; max <= 2; max++) {
            StoryDiscoveryPipeline pipeline = new StoryDiscoveryPipeline(root, max).registered(registry);
            List<RepositoryEvidence> commits = commits(pipeline, fixture);
            int slots = max;
            rows.addAll(questions.parallelStream().map(question -> row(pipeline, commits, slots, question)).toList());
        }
        Map<String, Object> output = new LinkedHashMap<>();
        output.put("split", split);
        output.put("latency", latency(root, registry, questions));
        output.put("results", rows);
        Files.writeString(Path.of(System.getenv("STORY_0311_OUTPUT")),
                JSON.writerWithDefaultPrettyPrinter().writeValueAsString(output) + "\n");
    }

    private static Map<String, Object> row(
            StoryDiscoveryPipeline pipeline, List<RepositoryEvidence> commits, int max, JsonNode question) {
        String text = question.get("question").asText();
        return row(pipeline.ask(text, null, List.of(), commits), pipeline.collect(text).storyDiscovery(), max, question);
    }

    static Map<String, Object> row(RepositoryContext context, StoryDiscoveryTrace trace, int max, JsonNode question) {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("corpusId", question.get("corpusId").asText());
        row.put("id", question.get("id").asText());
        row.put("maxDiscovered", max);
        row.put("deliveredStories", paths(delivered(context, "STORY_DOCUMENT")));
        row.put("deliveredAdrs", paths(delivered(context, "ADR_DOCUMENT")));
        row.put("storyMetadata", delivered(context, "STORY_DOCUMENT").stream().map(item -> {
            Map<String, String> metadata = new LinkedHashMap<>();
            for (String key : List.of("storyRegistryStatus", "storyFileStatus", "applicability",
                    "implementationEvidence", "deliveredCharacterRanges")) {
                metadata.put(key, item.extractionMetadata().get(key));
            }
            metadata.put("characters", Integer.toString(item.content().text().length()));
            return metadata;
        }).toList());
        if (trace != null) {
            row.put("eligibleCount", trace.eligible().size());
            row.put("admissions", trace.admissions().entrySet().stream()
                    .filter(entry -> !DocumentBodyCollector.ADMISSION_CORPUS_SLOT_LIMIT.equals(entry.getValue()))
                    .map(entry -> entry.getKey() + "=" + entry.getValue()).toList());
            row.put("expectedRanks", StreamSupport.stream(question.path("expectedStoryPaths").spliterator(), false)
                    .map(path -> Map.of("lexical", trace.lexical().indexOf(path.asText()) + 1,
                            "eligible", trace.eligible().indexOf(path.asText()) + 1)).toList());
        }
        row.put("otherFilesWithText", context.evidence().stream().filter(item -> !item.kind().endsWith("_DOCUMENT")
                && item.content() != null && item.content().text() != null).count());
        row.put("usedTokens", context.usedTokens());
        row.put("contextDigest", context.contextDigest());
        return row;
    }

    /** Document collection alone, sequential: a cold build, then warm rounds with the channel off and on. */
    private static Map<String, Object> latency(Path root, List<EngineeringStory> registry, List<JsonNode> questions) {
        StoryDiscoveryPipeline off = new StoryDiscoveryPipeline(root, 0).registered(registry);
        StoryDiscoveryPipeline on = new StoryDiscoveryPipeline(root, 2).registered(registry);
        String first = questions.getFirst().get("question").asText();
        double coldOff = millis(off, first);
        double coldOn = millis(on, first);
        List<Double> added = new ArrayList<>();
        for (JsonNode question : questions) {
            String text = question.get("question").asText();
            List<Double> offTimes = new ArrayList<>();
            List<Double> onTimes = new ArrayList<>();
            for (int round = 0; round < LATENCY_ROUNDS; round++) {
                offTimes.add(millis(off, text));
                onTimes.add(millis(on, text));
            }
            added.add(median(onTimes) - median(offTimes));
        }
        added.sort(null);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("coldOffMs", coldOff);
        result.put("coldOnMs", coldOn);
        result.put("warmAddedMedianMs", median(added));
        result.put("warmAddedP95Ms", added.get((int) Math.ceil(added.size() * 0.95) - 1));
        result.put("warmAddedMaxMs", added.getLast());
        return result;
    }

    static double millis(StoryDiscoveryPipeline pipeline, String question) {
        long start = System.nanoTime();
        pipeline.collect(question);
        return (System.nanoTime() - start) / 1e6;
    }

    static double median(List<Double> values) {
        return values.stream().sorted().toList().get(values.size() / 2);
    }

    static List<RepositoryEvidence> commits(StoryDiscoveryPipeline pipeline, JsonNode fixture) {
        List<RepositoryEvidence> result = new ArrayList<>();
        for (JsonNode commit : fixture.get("commits")) {
            String hash = commit.get("commit").asText();
            result.add(new EvidenceFactory().create(
                    new EvidenceFactory.ContextRequestMetadata("git-history", "v1", "GIT"),
                    new EvidenceFactory.EvidenceInput(RepositoryContextLayer.GIT_HISTORY, "COMMIT",
                            "git:" + pipeline.sourceId + ":" + hash, commit.get("summary").asText(),
                            OffsetDateTime.parse(commit.get("committedAt").asText()).toInstant(), List.of(),
                            pipeline.sourceId.toString(), null, hash), 500));
        }
        return result;
    }
}
