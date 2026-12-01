package com.hopeful117.devlogai.retrieval.guard;

import com.hopeful117.devlogai.retrieval.guard.OutboundEmbeddingContentGuard.PatternName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;

/** Story 0270 AC6: golden positives, near-miss negatives and the real ADR corpus. */
class OutboundEmbeddingContentGuardTest {

    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "contact jane.doe@example.org for access | EMAIL",
            "-----BEGIN RSA PRIVATE KEY----- | PRIVATE_KEY",
            "-----BEGIN PRIVATE KEY----- | PRIVATE_KEY",
            "key sk-proj-AbCdEfGhIjKlMnOpQrStUvWx1234 | OPENAI_KEY",
            "AIzaSyA1234567890abcdefghijklmnopqrstu | GOOGLE_API_KEY",
            "ghp_0123456789abcdefghijABCDEFGHIJ012345 | GITHUB_TOKEN",
            "xoxb-1234567890-abcdefghij | SLACK_TOKEN",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U | JWT",
            "AKIAIOSFODNN7EXAMPLE | AWS_ACCESS_KEY_ID",
            "password = hunter2hunter2 | CREDENTIAL_ASSIGNMENT",
            "client_secret: 'zq81Lw9xYv0T' | CREDENTIAL_ASSIGNMENT"
    })
    void detectsEachPatternWithoutReturningTheMatch(String text, PatternName expected) {
        var findings = OutboundEmbeddingContentGuard.scan(text);

        assertThat(findings).extracting(OutboundEmbeddingContentGuard.Finding::pattern).contains(expected);
        assertThat(findings.toString()).doesNotContain(text.trim());
        assertThat(OutboundEmbeddingContentGuard.blocks(text)).isTrue();
    }

    @ParameterizedTest
    @ValueSource(strings = {
            "The password policy requires rotation every 90 days.",
            "Store the API key in the secret manager, never in Git.",
            "api_key: ${EMBEDDING_API_KEY}",
            "password=<entered by the human>",
            "See https://example.org/docs and ADR-080 D13.",
            "sk-short",
            "Use the access_token claim from the JWT header.",
            "Contact the team in #retrieval."
    })
    void ignoresNearMisses(String text) {
        assertThat(OutboundEmbeddingContentGuard.scan(text)).isEmpty();
    }

    @Test
    void realAdrCorpusPasses() throws IOException {
        try (var files = Files.list(Path.of("..", "docs", "decisions"))) {
            var hits = files.filter(file -> file.getFileName().toString().matches("ADR-\\d{3,}\\.md"))
                    .flatMap(file -> {
                        try {
                            return OutboundEmbeddingContentGuard.scan(Files.readString(file, StandardCharsets.UTF_8))
                                    .stream().map(finding -> file.getFileName() + " " + finding.pattern());
                        } catch (IOException failure) {
                            throw new IllegalStateException(failure);
                        }
                    }).toList();
            assertThat(hits).isEmpty();
        }
    }
}
