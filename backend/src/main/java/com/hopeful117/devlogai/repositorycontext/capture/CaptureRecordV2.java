package com.hopeful117.devlogai.repositorycontext.capture;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.hopeful117.devlogai.repositorycontext.AdrDiscoveryTrace;
import com.hopeful117.devlogai.repositorycontext.StoryDiscoveryTrace;

import java.util.List;

/**
 * Story 0272 D2: live capture protocol {@code story-0272-adr-capture/v2}. v1 fields plus the
 * text-free ADR discovery trace and the ADR discovery warnings. {@code condition} follows the
 * ADR semantic flag. Consumed by {@code ai-engine/evaluations/adr_retrieval.py}.
 */
public record CaptureRecordV2(
        String protocolVersion,
        String capturedAt,
        String scenarioId,
        String projectSlug,
        String revision,
        String question,
        int candidateCount,
        int selectedCount,
        int estimatedTokens,
        boolean truncated,
        long latencyMs,
        String contextDigest,
        String condition,
        AdrDiscoveryTrace adrDiscovery,
        List<String> adrWarnings,
        @JsonInclude(JsonInclude.Include.NON_NULL) StoryDiscoveryTrace storyDiscovery,
        List<CaptureRecord.CandidateCapture> candidates
) {
}
