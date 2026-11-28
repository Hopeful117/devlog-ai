package com.hopeful117.devlogai.ai.engine.dto;

import com.hopeful117.devlogai.contracts.engineeringcontext.StoryContextAnalysisResult;
import com.hopeful117.devlogai.ai.engine.exception.InvalidAiTaskResultException;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record AiTaskResultRequest(
        @NotNull UUID correlationId,
        String externalJobId,
        @NotNull AiTaskResultStatus status,
        @NotNull Instant completedAt,
        @NotNull List<@Valid AiProposalResult> proposals,
        @Valid AiTaskResultError error,
        @Valid PromptExecutionMetadata promptExecution,
        @Valid AnalysisSynthesisResult synthesis,
        @Valid StoryContextAnalysisResult analysisResult,
        Map<String, Object> followUpResult,
        @Valid List<AiInteractionTraceRequest> interactionTraces,
        String investigationStopReason,
        Integer investigationProviderGenerationCount,
        Long investigationProviderElapsedMillis,
        Long investigationProviderOutputTokens,
        Map<String, Object> investigationProtocol,
        Map<String, Object> evaluationAccounting
) {
    public AiTaskResultRequest {
        interactionTraces = interactionTraces == null
                ? List.of()
                : Collections.unmodifiableList(new ArrayList<>(interactionTraces));
    }

    /** Validates payloads decoded after raw-body HMAC authentication. */
    public void validateCallbackContract() {
        if (correlationId == null || status == null || completedAt == null || proposals == null) {
            throw new InvalidAiTaskResultException("AI task result callback is missing required fields");
        }
        AiTaskResultCallbackContractValidator.validateInteractionTraces(interactionTraces);
        for (AiProposalResult proposal : proposals) {
            if (proposal == null || proposal.type() == null || proposal.payload() == null
                    || proposal.confidence() == null) {
                throw new InvalidAiTaskResultException("AI task result callback contains an incomplete proposal");
            }
        }
        if (followUpResult != null && followUpResult.isEmpty()) {
            throw new InvalidAiTaskResultException("followUpResult must not be empty");
        }
    }

    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error) {
        this(correlationId, externalJobId, status, completedAt, proposals, error,
                null, null, null, null, List.of(), null, null, null, null, null, null);
    }

    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error,
                               PromptExecutionMetadata promptExecution, AnalysisSynthesisResult synthesis) {
        this(correlationId, externalJobId, status, completedAt, proposals, error,
                promptExecution, synthesis, null, null, List.of(), null, null, null, null, null, null);
    }

    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error,
                               PromptExecutionMetadata promptExecution,
                               AnalysisSynthesisResult synthesis,
                               StoryContextAnalysisResult analysisResult) {
        this(correlationId, externalJobId, status, completedAt, proposals, error,
                promptExecution, synthesis, analysisResult, null, List.of(), null, null, null, null, null, null);
    }

    /** Compatibility constructor for callers that provide interaction traces. */
    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error,
                               PromptExecutionMetadata promptExecution,
                               AnalysisSynthesisResult synthesis,
                                StoryContextAnalysisResult analysisResult,
                                List<AiInteractionTraceRequest> interactionTraces) {
        this(correlationId, externalJobId, status, completedAt, proposals, error,
                promptExecution, synthesis, analysisResult, null, interactionTraces, null, null, null, null, null, null);
    }

    /** Compatibility constructor for the pre-trace full callback contract. */
    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error,
                               PromptExecutionMetadata promptExecution, AnalysisSynthesisResult synthesis,
                               StoryContextAnalysisResult analysisResult, Map<String, Object> followUpResult,
                               List<AiInteractionTraceRequest> interactionTraces, String investigationStopReason,
                               Integer investigationProviderGenerationCount,
                               Long investigationProviderElapsedMillis,
                               Long investigationProviderOutputTokens) {
        this(correlationId, externalJobId, status, completedAt, proposals, error, promptExecution, synthesis,
                analysisResult, followUpResult, interactionTraces, investigationStopReason,
                investigationProviderGenerationCount, investigationProviderElapsedMillis,
                investigationProviderOutputTokens, null, null);
    }

    /** Compatibility constructor for callbacks before evaluation accounting. */
    public AiTaskResultRequest(UUID correlationId, String externalJobId,
                               AiTaskResultStatus status, Instant completedAt,
                               List<AiProposalResult> proposals, AiTaskResultError error,
                               PromptExecutionMetadata promptExecution, AnalysisSynthesisResult synthesis,
                               StoryContextAnalysisResult analysisResult, Map<String, Object> followUpResult,
                               List<AiInteractionTraceRequest> interactionTraces, String investigationStopReason,
                               Integer investigationProviderGenerationCount,
                               Long investigationProviderElapsedMillis,
                               Long investigationProviderOutputTokens,
                               Map<String, Object> investigationProtocol) {
        this(correlationId, externalJobId, status, completedAt, proposals, error, promptExecution, synthesis,
                analysisResult, followUpResult, interactionTraces, investigationStopReason,
                investigationProviderGenerationCount, investigationProviderElapsedMillis,
                investigationProviderOutputTokens, investigationProtocol, null);
    }
}
