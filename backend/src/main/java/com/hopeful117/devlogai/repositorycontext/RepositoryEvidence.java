package com.hopeful117.devlogai.repositorycontext;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import com.hopeful117.devlogai.repositorycontext.intelligence.EvidenceScore;

public record RepositoryEvidence(
        RepositoryContextLayer layer,
        String kind,
        String reference,
        String summary,
        Instant occurredAt,
        EvidenceScore score,
        List<String> relatedReferences,
        EvidenceProvenance provenance,
        Map<String, String> extractionMetadata,
        int estimatedTokens,
        List<String> rankingReasons,
        RepositoryEvidenceContent content,
        RepositoryEvidenceSymbols symbols
) {
    /**
     * Metadata key for a question-driven discovery match. The value is the reason,
     * followed by {@code :score} when the match was measured; one key keeps the
     * serialized request small.
     */
    private static final String QUESTION_DISCOVERY = "questionDiscovery";

    public RepositoryEvidence {
        relatedReferences = List.copyOf(relatedReferences);
        extractionMetadata = Map.copyOf(extractionMetadata);
        rankingReasons = List.copyOf(rankingReasons);
    }

    public RepositoryEvidence(
            RepositoryContextLayer layer, String kind, String reference,
            String summary, Instant occurredAt, EvidenceScore score,
            List<String> relatedReferences, EvidenceProvenance provenance,
            Map<String, String> extractionMetadata, int estimatedTokens,
            List<String> rankingReasons
    ) {
        this(layer, kind, reference, summary, occurredAt, score,
                relatedReferences, provenance, extractionMetadata,
                estimatedTokens, rankingReasons, null, null);
    }

    public RepositoryEvidence(
            RepositoryContextLayer layer, String kind, String reference,
            String summary, Instant occurredAt, EvidenceScore score,
            List<String> relatedReferences, EvidenceProvenance provenance,
            Map<String, String> extractionMetadata, int estimatedTokens,
            List<String> rankingReasons, RepositoryEvidenceContent content
    ) {
        this(layer, kind, reference, summary, occurredAt, score,
                relatedReferences, provenance, extractionMetadata,
                estimatedTokens, rankingReasons, content, null);
    }

    public int relevanceScore() {
        return score.finalScore();
    }

    public RepositoryEvidence withRanking(EvidenceScore score, List<String> reasons) {
        return new RepositoryEvidence(layer, kind, reference, summary, occurredAt,
                score, relatedReferences, provenance, extractionMetadata,
                estimatedTokens, reasons, content, symbols);
    }

    /**
     * Relevance (0-100) measured by question-driven discovery from the file name
     * and content; 0 when absent or malformed, so it never raises relevance alone.
     */
    public int questionDiscoveryScore() {
        String value = extractionMetadata.get(QUESTION_DISCOVERY);
        if (value == null) return 0;
        try {
            return Math.clamp(Integer.parseInt(value.substring(value.indexOf(':') + 1)), 0, 100);
        } catch (NumberFormatException ignored) {
            return 0;
        }
    }

    public RepositoryEvidence withExtractionMetadata(Map<String, String> metadata) {
        return new RepositoryEvidence(layer, kind, reference, summary, occurredAt,
                score, relatedReferences, provenance, metadata, estimatedTokens,
                rankingReasons, content, symbols);
    }

    public RepositoryEvidence withContent(RepositoryEvidenceContent value) {
        int previousContentTokens = content == null ? 0
                : (contentCharacters(content) + 3) / 4;
        int baseEstimate = Math.max(1, estimatedTokens - previousContentTokens);
        int tokens = estimateTokens(value, symbols, baseEstimate);
        return new RepositoryEvidence(layer, kind, reference, summary, occurredAt,
                score, relatedReferences, provenance, extractionMetadata, tokens,
                rankingReasons, value, symbols);
    }

    public RepositoryEvidence withSymbols(RepositoryEvidenceSymbols value) {
        int previousSymbolTokens = symbols == null ? 0
                : (symbolCharacters(symbols) + 3) / 4;
        int baseEstimate = Math.max(1, estimatedTokens - previousSymbolTokens);
        int tokens = estimateTokens(content, value, baseEstimate);
        return new RepositoryEvidence(layer, kind, reference, summary, occurredAt,
                score, relatedReferences, provenance, extractionMetadata, tokens,
                rankingReasons, content, value);
    }

    private int estimateTokens(
            RepositoryEvidenceContent contentValue,
            RepositoryEvidenceSymbols symbolValue
    ) {
        return estimateTokens(contentValue, symbolValue, estimatedTokens);
    }

    private int estimateTokens(
            RepositoryEvidenceContent contentValue,
            RepositoryEvidenceSymbols symbolValue,
            int minimum
    ) {
        int characters = summary.length() + reference.length()
                + contentCharacters(contentValue) + symbolCharacters(symbolValue);
        return Math.max(minimum, Math.max(1, (characters + 3) / 4));
    }

    private int contentCharacters(RepositoryEvidenceContent value) {
        if (value == null) return 0;
        int total = java.util.stream.Stream.of(
                        value.text(), value.reason(), value.policyId(),
                        value.policyVersion(), value.revision(),
                        value.allocationPolicyId(), value.allocationPolicyVersion())
                .filter(java.util.Objects::nonNull)
                .mapToInt(String::length).sum();
        total += value.allocationReasons().stream().mapToInt(String::length).sum();
        if (value.passage() != null) {
            total += String.valueOf(value.passage().startLine()).length()
                    + String.valueOf(value.passage().endLine()).length()
                    + value.passage().revision().length()
                    + value.passage().state().length()
                    + value.passage().stages().stream().mapToInt(String::length).sum()
                    + value.passage().segments().stream().mapToInt(segment ->
                    String.valueOf(segment.startLine()).length()
                            + String.valueOf(segment.endLine()).length()
                            + String.valueOf(segment.textStartOffset()).length()
                            + String.valueOf(segment.textEndOffset()).length()).sum()
                    + (value.passage().reason() == null ? 0
                    : value.passage().reason().length());
        }
        return total;
    }

    private int symbolCharacters(RepositoryEvidenceSymbols value) {
        if (value == null) return 0;
        int total = java.util.stream.Stream.of(value.reason(), value.policyId(),
                        value.policyVersion(), value.extractorId(),
                        value.extractorVersion(), value.revision())
                .filter(java.util.Objects::nonNull).mapToInt(String::length).sum();
        total += value.allocationReasons().stream().mapToInt(String::length).sum();
        for (RepositoryEvidenceSymbols.JavaDeclaration declaration
                : value.declarations()) {
            total += java.util.stream.Stream.of(declaration.name(),
                            declaration.owningType(), declaration.returnType())
                    .filter(java.util.Objects::nonNull)
                    .mapToInt(String::length).sum();
            total += declaration.modifiers().stream().mapToInt(String::length).sum();
            total += declaration.annotations().stream().mapToInt(String::length).sum();
            total += declaration.parameters().stream().mapToInt(parameter ->
                    parameter.type().length() + parameter.name().length()).sum();
            total += 32;
        }
        return total;
    }

    public record EvidenceProvenance(
            String sourceType,
            String repositoryLocation,
            String originatingFile,
            String identifier
    ) {
    }
}
