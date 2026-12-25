package com.hopeful117.devlogai.ai.engine.controller;

import com.hopeful117.devlogai.authorization.ProjectRouteAccess;
import jakarta.servlet.http.HttpServletRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultAcknowledgement;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
import com.hopeful117.devlogai.ai.engine.service.AiTaskResultService;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.storycontextanalysis.service.StoryContextAgentCallbackFacade;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/ai/tasks")
public class AiTaskResultController {

    private final AiTaskResultService aiTaskResultService;
    private final AiTaskRepository aiTaskRepository;
    private final StoryContextAgentCallbackFacade storyContextAgentCallbackFacade;
    private final ProjectRouteAccess access;

    public AiTaskResultController(AiTaskResultService aiTaskResultService,
                                  AiTaskRepository aiTaskRepository,
                                  StoryContextAgentCallbackFacade storyContextAgentCallbackFacade,
                                  ProjectRouteAccess access) {
        this.aiTaskResultService = aiTaskResultService;
        this.aiTaskRepository = aiTaskRepository;
        this.storyContextAgentCallbackFacade = storyContextAgentCallbackFacade;
        this.access = access;
    }

    /**
     * The AI Engine does not use this route: it sends every result to the signed Story Context Agent callback.
     * Here the caller is a signed-in user, so the rule of the other project writes applies.
     */
    @PostMapping("/{correlationId}/result")
    public ResponseEntity<AiTaskResultAcknowledgement> receiveResult(
            @PathVariable UUID correlationId,
            @Valid @RequestBody AiTaskResultRequest request,
            HttpServletRequest httpRequest
    ) {
        access.requireOwner(httpRequest, () -> aiTaskRepository.findProjectIdByCorrelationId(correlationId)
                .orElseThrow(() -> new EntityNotFoundException("AI task", correlationId)), "AI task", correlationId);
        var task = aiTaskRepository.findByCorrelationId(correlationId)
                .orElseThrow(() -> new EntityNotFoundException("AI task", correlationId));
        if (task.getTaskType() == AiTaskType.STORY_CONTEXT_ANALYSIS) {
            return ResponseEntity.ok(storyContextAgentCallbackFacade.callback(task.getId(), request));
        }
        return ResponseEntity.ok(aiTaskResultService.handle(correlationId, request));
    }
}
