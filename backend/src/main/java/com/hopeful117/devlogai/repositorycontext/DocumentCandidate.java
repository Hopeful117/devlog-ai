package com.hopeful117.devlogai.repositorycontext;

import java.time.Instant;

/**
 * Document candidate for budget prioritization.
 * Immutable record capturing all metadata needed for deterministic prioritization.
 */
public record DocumentCandidate(
        String kind,
        String path,
        String label,
        RepositoryContextLayer layer,
        String evidenceRef,
        Instant occurredAt,
        String sourceId,
        String relativePath,
        String adrNumber,      // for ADR_DOCUMENT
        int storyNumber,       // for STORY_DOCUMENT (referenced)
        boolean isMainStory,   // for STORY_DOCUMENT
        int discoveryRelevance,
        boolean relationshipDiscovered,
        boolean questionDiscovered,
        int hybridRrfScore
) {
    public DocumentCandidate(
            String kind,
            String path,
            String label,
            RepositoryContextLayer layer,
            String evidenceRef,
            Instant occurredAt,
            String sourceId,
            String relativePath,
            String adrNumber,
            int storyNumber,
            boolean isMainStory,
            int discoveryRelevance,
            boolean relationshipDiscovered,
            boolean questionDiscovered
    ) {
        this(kind, path, label, layer, evidenceRef, occurredAt, sourceId, relativePath,
                adrNumber, storyNumber, isMainStory, discoveryRelevance,
                relationshipDiscovered, questionDiscovered, 0);
    }

    public DocumentCandidate(
            String kind,
            String path,
            String label,
            RepositoryContextLayer layer,
            String evidenceRef,
            Instant occurredAt,
            String sourceId,
            String relativePath,
            String adrNumber,
            int storyNumber,
            boolean isMainStory
    ) {
        this(kind, path, label, layer, evidenceRef, occurredAt, sourceId, relativePath,
                adrNumber, storyNumber, isMainStory, 0, false, false);
    }

    public DocumentCandidate withQuestionDiscovery(int relevance) {
        return new DocumentCandidate(kind, path, label, layer, evidenceRef, occurredAt,
                sourceId, relativePath, adrNumber, storyNumber, isMainStory,
                Math.max(discoveryRelevance, relevance), relationshipDiscovered, true, hybridRrfScore);
    }

    public DocumentCandidate withRelationshipDiscovery() {
        return new DocumentCandidate(kind, path, label, layer, evidenceRef, occurredAt,
                sourceId, relativePath, adrNumber, storyNumber, isMainStory,
                discoveryRelevance, true, questionDiscovered, hybridRrfScore);
    }

    public DocumentCandidate withHybridRrfScore(int score) {
        return new DocumentCandidate(kind, path, label, layer, evidenceRef, occurredAt,
                sourceId, relativePath, adrNumber, storyNumber, isMainStory,
                discoveryRelevance, relationshipDiscovered, questionDiscovered, score);
    }

    /** Story 0311: a Story found by the question only, neither the main Story nor a related one. */
    public boolean isDiscoveredStory() {
        return "STORY_DOCUMENT".equals(kind) && questionDiscovered && !relationshipDiscovered && !isMainStory;
    }

    public int parsedAdrNumber() {
        if (adrNumber == null || adrNumber.isBlank()) return Integer.MAX_VALUE;
        try {
            return Integer.parseInt(adrNumber);
        } catch (NumberFormatException e) {
            return Integer.MAX_VALUE;
        }
    }

    public int storyNumber() {
        return storyNumber;
    }

    public boolean isMainStory() {
        return isMainStory;
    }
}
