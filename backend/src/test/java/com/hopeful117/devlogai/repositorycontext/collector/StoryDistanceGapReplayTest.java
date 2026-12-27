package com.hopeful117.devlogai.repositorycontext.collector;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Story 0315 AC-7: the production rule applied to the distances published by Story 0314. It checks the
 * numbers that motivated the rule. It is not evidence of quality: the rule was chosen from these results.
 */
class StoryDistanceGapReplayTest {
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final Path SCENARIOS = Path.of(Files.isDirectory(Path.of("ai-engine")) ? "" : "..")
            .resolve("ai-engine/evaluations/scenarios");
    private static final double GAP = 0.01;
    private static final double SEARCH_LIMIT = 0.40;

    @Test
    void thePublishedDistancesGiveTheCountsOfTheStory() {
        Map<String, JsonNode> questions = new HashMap<>();
        for (String corpus : List.of("story-0311-story-lexical-v1", "story-0314-story-hybrid-v1")) {
            JsonNode manifest = read(corpus + "/manifest.json");
            manifest.get("questions").forEach(question -> questions.put(
                    manifest.get("corpusId").asText() + "/" + question.get("id").asText(), question));
        }
        int rows = 0;
        int right = 0;
        int wrong = 0;
        int withoutAnswer = 0;
        int adrQuestions = 0;
        for (JsonNode row : read("story-0314-story-hybrid-v1/results.json").get("results").get("WORDS_AND_SEMANTICS")) {
            if (row.get("maxDiscovered").asInt() != 1) continue;
            rows++;
            Double gap = StoryLexicalDiscovery.distanceGap(row.get("semanticTop").valueStream()
                    .map(hit -> hit.get("distance").asDouble()).toList(), SEARCH_LIMIT);
            if (!StoryLexicalDiscovery.clearMatch(gap, GAP) || row.get("deliveredStories").isEmpty()) continue;
            List<String> delivered = row.get("deliveredStories").valueStream().map(JsonNode::asText).toList();
            JsonNode question = questions.get(row.get("corpusId").asText() + "/" + row.get("id").asText());
            if (question == null) {
                adrQuestions++;
            } else if (question.get("expectedStoryPaths").isEmpty()) {
                withoutAnswer++;
            } else if (question.get("expectedStoryPaths").valueStream().anyMatch(path -> delivered.contains(path.asText()))) {
                right++;
            } else {
                wrong++;
            }
        }
        assertThat(rows).isEqualTo(129);
        assertThat(List.of(right, wrong, withoutAnswer, adrQuestions)).containsExactly(26, 5, 0, 33);
    }

    private static JsonNode read(String file) {
        return JSON.readTree(SCENARIOS.resolve(file).toFile());
    }
}
