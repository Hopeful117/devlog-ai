package com.hopeful117.devlogai.ai.task.mapper;

import com.hopeful117.devlogai.ai.task.dto.request.CreateAiTaskRequest;
import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;

@Mapper(componentModel = "spring")
public interface AiTaskMapper {

    @Mapping(target = "id", ignore = true)
    @Mapping(target = "analysis", ignore = true)
    @Mapping(target = "correlationId", ignore = true)
    @Mapping(target = "status", ignore = true)
    @Mapping(target = "intentId", ignore = true)
    @Mapping(target = "intentVersion", ignore = true)
    @Mapping(target = "intentSnapshot", ignore = true)
    @Mapping(target = "userGuidanceSnapshot", ignore = true)
    @Mapping(target = "promptRequestId", ignore = true)
    @Mapping(target = "promptVersion", ignore = true)
    @Mapping(target = "provider", ignore = true)
    @Mapping(target = "modelIdentifier", ignore = true)
    @Mapping(target = "promptContentDigest", ignore = true)
    @Mapping(target = "contextDigest", ignore = true)
    @Mapping(target = "projectionDigest", ignore = true)
    @Mapping(target = "selectedKnowledgeSnapshot", ignore = true)
    @Mapping(target = "aiReferenceMappingSnapshot", ignore = true)
    @Mapping(target = "selectionVersion", ignore = true)
    @Mapping(target = "selectionDigest", ignore = true)
    @Mapping(target = "contextSnapshot", ignore = true)
    @Mapping(target = "investigationState", ignore = true)
    @Mapping(target = "externalJobId", ignore = true)
    @Mapping(target = "aiEngineAcceptedAt", ignore = true)
    @Mapping(target = "aiEngineSubmissionDurationMs", ignore = true)
    @Mapping(target = "aiEngineSubmissionError", ignore = true)
    @Mapping(target = "attemptCount", ignore = true)
    @Mapping(target = "failureCode", ignore = true)
    @Mapping(target = "failureMessage", ignore = true)
    @Mapping(target = "createdAt", ignore = true)
    @Mapping(target = "submittedAt", ignore = true)
    @Mapping(target = "startedAt", ignore = true)
    @Mapping(target = "completedAt", ignore = true)
    @Mapping(target = "deadlineAt", ignore = true)
    @Mapping(target = "terminalReason", ignore = true)
    @Mapping(target = "recoveryAction", ignore = true)
    AiTask toEntity(CreateAiTaskRequest request);

    @Mapping(target = "analysisId", source = "analysis.id")
    AiTaskResponse toResponse(AiTask entity);
}
