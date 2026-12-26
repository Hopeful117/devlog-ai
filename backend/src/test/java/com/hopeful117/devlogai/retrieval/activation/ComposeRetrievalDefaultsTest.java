package com.hopeful117.devlogai.retrieval.activation;

import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;

/** Story 0270 AC1: Compose defaults keep every retrieval activation inert. */
class ComposeRetrievalDefaultsTest {

    private static final Pattern VARIABLE = Pattern.compile(
            "^\\s+([A-Z0-9_]+):\\s*\\$\\{\\1:-([^}]*)}\\s*$", Pattern.MULTILINE);

    private static java.util.Map<String, String> backendDefaults() throws IOException {
        String compose = Files.readString(Path.of("..", "docker-compose.yml"));
        java.util.Map<String, String> defaults = new java.util.HashMap<>();
        Matcher matcher = VARIABLE.matcher(compose);
        while (matcher.find()) defaults.put(matcher.group(1), matcher.group(2));
        return defaults;
    }

    @Test
    void retrievalActivationDefaultsAreInert() throws IOException {
        var defaults = backendDefaults();

        assertThat(defaults).containsEntry("RETRIEVAL_SEMANTIC_ENABLED", "false")
                .containsEntry("RETRIEVAL_ADR_INDEXING_ENABLED", "false")
                .containsEntry("RETRIEVAL_ADR_BACKFILL_ENABLED", "false")
                .containsEntry("RETRIEVAL_ADR_ADMIN_TRIGGER_ENABLED", "false")
                .containsEntry("RETRIEVAL_ADR_SEMANTIC_ENABLED", "false")
                .containsEntry("RETRIEVAL_EMBEDDING_QUOTA_AGENT_RESUME_ENABLED", "false")
                .containsEntry("RETRIEVAL_FUSION_LEXICAL_DEPTH", "3")
                .containsEntry("RETRIEVAL_FUSION_SEMANTIC_FLOOR_DISTANCE", "0.30")
                .containsEntry("RETRIEVAL_ADR_LEXICAL_MIN_TERM_COVERAGE", "0.5")
                .containsEntry("RETRIEVAL_STORY_LEXICAL_ENABLED", "false")
                .containsEntry("RETRIEVAL_STORY_LEXICAL_MAX_DISCOVERED", "1")
                .containsEntry("RETRIEVAL_STORY_SEMANTIC_ENABLED", "false")
                .containsEntry("RETRIEVAL_STORY_INDEXING_ENABLED", "false")
                .containsEntry("RETRIEVAL_STORY_FUSION_SEMANTIC_FIRST_DISTANCE", "0.40")
                .containsEntry("RETRIEVAL_ADR_EXCERPT_ENABLED", "true")
                .containsEntry("RETRIEVAL_ADR_EXCERPT_NEAR_TIE_DISTANCE", "0.007")
                .containsEntry("RETRIEVAL_ADR_FUSION_LEXICAL_WEIGHT", "1.0")
                .containsEntry("RETRIEVAL_ADR_FUSION_SEMANTIC_WEIGHT", "1.5")
                .containsEntry("RETRIEVAL_EMBEDDING_SPACE_PROVIDER", "")
                .containsEntry("RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL", "")
                .containsEntry("RETRIEVAL_EMBEDDING_SPACE_PROFILE", "")
                .containsEntry("EMBEDDING_PROVIDER", "")
                .containsEntry("EMBEDDING_API_KEY", "")
                .containsEntry("RETRIEVAL_ADR_MAX_CHUNKS_PER_DOCUMENT", "32")
                .containsEntry("RETRIEVAL_ADR_MAX_CHUNKS_PER_GENERATION", "400")
                .containsEntry("RETRIEVAL_ADR_MAX_PROVIDER_CALLS_PER_GENERATION", "400")
                .containsKeys("RETRIEVAL_EMBEDDING_MODEL", "RETRIEVAL_EMBEDDING_QUOTA_PROVIDER",
                        "RETRIEVAL_EMBEDDING_QUOTA_SCOPE");
    }

    @Test
    void envExampleKeepsGeminiActivationCommentedOut() throws IOException {
        String example = Files.readString(Path.of("..", ".env.example"));

        assertThat(example).doesNotContainPattern("(?m)^EMBEDDING_PROVIDER=\\S")
                .doesNotContainPattern("(?m)^RETRIEVAL_[A-Z_]*ENABLED=true")
                .doesNotContainPattern("(?m)^EMBEDDING_API_KEY=\\S");
    }
}
