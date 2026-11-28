package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.task.dto.response.AiTaskResponse;
import com.hopeful117.devlogai.ai.task.entity.AiTaskStatus;
import com.hopeful117.devlogai.ai.task.entity.AiTaskType;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.mapper.AiTaskMapper;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.authorization.AuthenticatedPrincipal;
import com.hopeful117.devlogai.authorization.CoreProjectAuthorizationService;
import com.hopeful117.devlogai.authorization.PrincipalKind;
import com.hopeful117.devlogai.authorization.ProjectMembershipRepository;
import com.hopeful117.devlogai.authorization.ProjectRole;
import com.hopeful117.devlogai.project.repository.ProjectRepository;
import com.hopeful117.devlogai.project.entity.Project;
import com.hopeful117.devlogai.project.entity.ProjectStatus;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class AuthorizedStoryContextSnapshotReaderTest {
    private static final UUID TASK_ID = UUID.randomUUID();
    private static final UUID PROJECT_ID = UUID.randomUUID();
    private static final AuthenticatedPrincipal PRINCIPAL = new AuthenticatedPrincipal(
            "human-1", PrincipalKind.HUMAN, "test");

    @Mock AiTaskRepository taskRepository;
    @Mock ProjectMembershipRepository membershipRepository;
    @Mock ProjectRepository projectRepository;
    @Mock AiTaskMapper mapper;
    private AuthorizedStoryContextSnapshotReader reader;

    @BeforeEach
    void setUp() {
        lenient().when(projectRepository.findById(PROJECT_ID)).thenReturn(Optional.of(Project.builder()
                .id(PROJECT_ID).name("project").slug("project").status(ProjectStatus.ACTIVE).build()));
        reader = new AuthorizedStoryContextSnapshotReader(taskRepository,
                new CoreProjectAuthorizationService(projectRepository, membershipRepository, "", ""),
                mapper, Clock.fixed(Instant.parse("2026-10-01T00:00:00Z"), ZoneOffset.UTC));
    }

    @Test
    void authorizedReaderMaterializesOnlyAfterMembershipAndTtlChecks() {
        var identity = identity(Instant.parse("2026-09-02T00:00:00Z"));
        var response = response();
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID)).thenReturn(Optional.of(identity));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any()))
                .thenReturn(true);
        AiTask task = new AiTask();
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(task));
        when(mapper.toResponse(any())).thenReturn(response);

        reader.readStoryContextSnapshot(PRINCIPAL, TASK_ID);
        verify(taskRepository).findById(TASK_ID);
        verify(mapper).toResponse(task);
    }

    @Test
    void otherProjectIsNotDisclosedAndDetailedProjectionIsNotLoaded() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-01T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(false);

        assertThrows(EntityNotFoundException.class,
                () -> reader.readStoryContextSnapshot(PRINCIPAL, TASK_ID));
        verify(taskRepository, never()).findById(TASK_ID);
        verifyNoInteractions(mapper);
    }

    @Test
    void expiredSnapshotIsRejectedWithoutMutationOrProjection() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-08-31T23:59:59Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);

        assertThrows(EntityNotFoundException.class,
                () -> reader.readStoryContextSnapshot(PRINCIPAL, TASK_ID));
        verify(taskRepository, never()).findById(TASK_ID);
        verifyNoInteractions(mapper);
    }

    @Test
    void unknownSnapshotIsRejectedBeforeMembershipOrProjection() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID)).thenReturn(Optional.empty());

        assertThrows(EntityNotFoundException.class,
                () -> reader.readStoryContextSnapshot(PRINCIPAL, TASK_ID));
        verifyNoInteractions(membershipRepository, mapper);
    }

    @Test
    void delegatedPrincipalCannotReadAnotherProjectSnapshot() {
        AuthenticatedPrincipal delegated = new AuthenticatedPrincipal(
                "human-1", PrincipalKind.HUMAN, "test", "mcp-actor",
                UUID.randomUUID().toString(), UUID.randomUUID().toString(),
                "MCP_STORY_AGENT_READ_RESULT");
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));

        assertThrows(EntityNotFoundException.class,
                () -> reader.readStoryContextSnapshot(delegated, TASK_ID));
        verifyNoInteractions(membershipRepository, mapper);
    }

    @Test
    void traceProjectionUsesAllowListAndNeverReturnsEvidenceContent() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);
        AiTask task = new AiTask();
        task.setInvestigationState(Map.of(
                "initialized", true,
                "protocolTraceVersion", "story-context-investigation-trace/v1",
                "actions", java.util.List.of(Map.of(
                        "actionId", "action-1", "kind", "READ_EVIDENCE_RANGE",
                        "outcome", "RESULTS", "requestDigest", "must-not-leak",
                        "result", Map.of("evidence", java.util.List.of(Map.of(
                                "reference", "file:source#L1", "content", "private source bytes",
                "revision", "rev", "startLine", 1, "endLine", 1))))),
                "protocolEvents", java.util.List.of(
                        Map.of("sequence", 0, "eventType", "PLAN"),
                        Map.of("sequence", 1, "eventType", "ACTION_DISPATCHED", "actionId", "action-1",
                                "capability", "READ_EVIDENCE_RANGE"),
                        Map.of("sequence", 2, "eventType", "FINAL", "stopReason", "COMPLETED"))));
        task.setContextSnapshot(Map.of("q1EvaluationAccounting", Map.ofEntries(
                Map.entry("contract", "devlog-ai-q1-technical-budgets-v1"),
                Map.entry("modelTurns", 2), Map.entry("generations", 2),
                Map.entry("providerCalls", 3), Map.entry("providerRetries", 1),
                Map.entry("networkAttempts", 3), Map.entry("toolOrActionOperations", 1),
                Map.entry("providerOutputTokens", 120),
                Map.entry("providerOutputTokenMeasurement", "MEASURED"),
                Map.entry("elapsedMillis", 2500), Map.entry("unapprovedPrompt", "must-not-leak"),
                Map.entry("budget", Map.of("maxModelTurns", 8)))));
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(task));

        Map<String, Object> projected = reader.readInvestigationTrace(PRINCIPAL, TASK_ID);

        assertEquals("core-investigation-trace/v1", projected.get("contractVersion"));
        assertEquals("COMPLETE", projected.get("traceStatus"));
        String serialized = projected.toString();
        assertFalse(serialized.contains("private source bytes"));
        assertFalse(serialized.contains("must-not-leak"));
        assertFalse(serialized.contains("unapprovedPrompt"));
        assertEquals(3, ((Map<?, ?>) projected.get("evaluationAccounting")).get("providerCalls"));
        assertEquals("AI_ENGINE_OBSERVATION",
                ((Map<?, ?>) projected.get("evaluationAccounting")).get("source"));
        assertEquals("AI_ENGINE_OBSERVATION",
                ((Map<?, ?>) ((java.util.List<?>) projected.get("protocolEvents")).get(1)).get("source"));
    }

    @Test
    void traceProjectionMarksMissingDuplicateAndMismatchedEventsIncompleteAndDistinguishesNoInvestigation() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);
        AiTask task = new AiTask();
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(task));

        Map<String, Object> action = Map.of("actionId", "action-1", "kind", "SEARCH_EVIDENCE");
        Map<String, Object> plan = Map.of("sequence", 0, "eventType", "PLAN");
        Map<String, Object> dispatched = Map.of(
                "sequence", 1, "eventType", "ACTION_DISPATCHED",
                "actionId", "action-1", "capability", "SEARCH_EVIDENCE");
        Map<String, Object> finalEvent = Map.of(
                "sequence", 2, "eventType", "FINAL", "stopReason", "COMPLETED");

        task.setInvestigationState(Map.of(
                "initialized", true,
                "protocolTraceVersion", "story-context-investigation-trace/v1",
                "actions", List.of(action),
                "protocolEvents", List.of(plan, finalEvent)));
        assertEquals("INCOMPLETE",
                reader.readInvestigationTrace(PRINCIPAL, TASK_ID).get("traceStatus"));

        task.setInvestigationState(Map.of(
                "initialized", true,
                "protocolTraceVersion", "story-context-investigation-trace/v1",
                "actions", List.of(action),
                "protocolEvents", List.of(plan, dispatched,
                        Map.of("sequence", 2, "eventType", "ACTION_DISPATCHED",
                                "actionId", "action-1", "capability", "SEARCH_EVIDENCE"),
                        Map.of("sequence", 3, "eventType", "FINAL", "stopReason", "COMPLETED"))));
        assertEquals("INCOMPLETE",
                reader.readInvestigationTrace(PRINCIPAL, TASK_ID).get("traceStatus"));

        task.setInvestigationState(Map.of(
                "initialized", true,
                "protocolTraceVersion", "story-context-investigation-trace/v1",
                "actions", List.of(action),
                "protocolEvents", List.of(plan,
                        Map.of("sequence", 1, "eventType", "ACTION_DISPATCHED",
                                "actionId", "different-action", "capability", "SEARCH_EVIDENCE"),
                        finalEvent)));
        assertEquals("INCOMPLETE",
                reader.readInvestigationTrace(PRINCIPAL, TASK_ID).get("traceStatus"));

        task.setInvestigationState(Map.of());
        assertEquals("NO_INVESTIGATION",
                reader.readInvestigationTrace(PRINCIPAL, TASK_ID).get("traceStatus"));
    }

    @Test
    void newTaskOwnedAccountingWinsOverLegacySnapshotWithoutMutatingEitherSource() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);
        Map<String, Object> currentAccounting = Map.ofEntries(
                Map.entry("contract", "devlog-ai-q1-technical-budgets-v2"),
                Map.entry("modelTurns", 0), Map.entry("generations", 0), Map.entry("providerCalls", 0),
                Map.entry("providerRetries", 0), Map.entry("networkAttempts", 0),
                Map.entry("toolOrActionOperations", 0),
                Map.entry("providerOutputTokenMeasurement", "UNKNOWN"),
                Map.entry("providerIdentity", "mock"),
                Map.entry("providerExecutionMode", "IN_PROCESS_TEST_DOUBLE"),
                Map.entry("budget", Map.of("maxModelTurns", 8)),
                Map.entry("credentialBindingId", "must-not-leak"),
                Map.entry("authorizationToken", "auth-secret"),
                Map.entry("internalPrompt", "private prompt"),
                Map.entry("rawModelResponse", "raw model output"));
        Map<String, Object> legacyAccounting = Map.of(
                "contract", "devlog-ai-q1-technical-budgets-v1",
                "providerCalls", 99);
        Map<String, Object> state = new java.util.LinkedHashMap<>(Map.of(
                "q1EvaluationAccounting", currentAccounting));
        Map<String, Object> snapshot = new java.util.LinkedHashMap<>(Map.of(
                "q1EvaluationAccounting", legacyAccounting));
        String originalState = state.toString();
        String originalSnapshot = snapshot.toString();
        AiTask task = new AiTask();
        task.setInvestigationState(state);
        task.setContextSnapshot(snapshot);
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(task));

        Map<String, Object> projected = reader.readInvestigationTrace(PRINCIPAL, TASK_ID);

        assertEquals("NO_INVESTIGATION", projected.get("traceStatus"));
        Map<?, ?> accounting = (Map<?, ?>) projected.get("evaluationAccounting");
        assertEquals(0, accounting.get("providerCalls"));
        assertEquals("AI_ENGINE_OBSERVATION", accounting.get("source"));
        assertEquals("UNKNOWN", accounting.get("providerOutputTokenMeasurement"));
        assertFalse(accounting.containsKey("providerOutputTokens"));
        String serialized = projected.toString();
        assertFalse(serialized.contains("must-not-leak"));
        assertFalse(serialized.contains("auth-secret"));
        assertFalse(serialized.contains("private prompt"));
        assertFalse(serialized.contains("raw model output"));
        assertEquals(originalState, state.toString());
        assertEquals(originalSnapshot, snapshot.toString());
    }

    @Test
    void legacyAccountingIsReadWithoutMigratingOrChangingTheSnapshot() {
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);
        Map<String, Object> legacyAccounting = Map.of(
                "contract", "devlog-ai-q1-technical-budgets-v1",
                "providerCalls", 0,
                "providerOutputTokenMeasurement", "UNKNOWN",
                "internalPrompt", "must-not-leak");
        Map<String, Object> snapshot = new java.util.LinkedHashMap<>(Map.of(
                "q1EvaluationAccounting", legacyAccounting));
        String originalSnapshot = snapshot.toString();
        AiTask task = new AiTask();
        task.setContextSnapshot(snapshot);
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(task));

        Map<String, Object> projected = reader.readInvestigationTrace(PRINCIPAL, TASK_ID);

        assertEquals(0, ((Map<?, ?>) projected.get("evaluationAccounting")).get("providerCalls"));
        assertFalse(projected.toString().contains("must-not-leak"));
        assertEquals(originalSnapshot, snapshot.toString());
        assertEquals(null, task.getInvestigationState());
    }

    @Test
    void accountingProjectionIsScopedToTheAuthorizedTaskIdentity() {
        UUID otherTaskId = UUID.randomUUID();
        when(taskRepository.findStoryContextSnapshotIdentity(TASK_ID))
                .thenReturn(Optional.of(identity(Instant.parse("2026-09-02T00:00:00Z"))));
        when(taskRepository.findStoryContextSnapshotIdentity(otherTaskId))
                .thenReturn(Optional.of(new SnapshotIdentity(
                        otherTaskId, PROJECT_ID, AiTaskType.STORY_CONTEXT_ANALYSIS,
                        Instant.parse("2026-09-02T00:00:00Z"))));
        when(membershipRepository.existsByPrincipalIdAndProjectIdAndRoleIn(
                eq("human-1"), eq(PROJECT_ID), any())).thenReturn(true);
        AiTask first = new AiTask();
        first.setInvestigationState(Map.of("q1EvaluationAccounting", Map.of("providerCalls", 1)));
        AiTask second = new AiTask();
        second.setInvestigationState(Map.of("q1EvaluationAccounting", Map.of("providerCalls", 7)));
        when(taskRepository.findById(TASK_ID)).thenReturn(Optional.of(first));
        when(taskRepository.findById(otherTaskId)).thenReturn(Optional.of(second));

        Map<String, Object> firstProjection = reader.readInvestigationTrace(PRINCIPAL, TASK_ID);
        Map<String, Object> secondProjection = reader.readInvestigationTrace(PRINCIPAL, otherTaskId);

        assertEquals(1, ((Map<?, ?>) firstProjection.get("evaluationAccounting")).get("providerCalls"));
        assertEquals(7, ((Map<?, ?>) secondProjection.get("evaluationAccounting")).get("providerCalls"));
        verify(taskRepository).findById(TASK_ID);
        verify(taskRepository).findById(otherTaskId);
    }

    private SnapshotIdentity identity(Instant createdAt) {
        return new SnapshotIdentity(TASK_ID, PROJECT_ID, AiTaskType.STORY_CONTEXT_ANALYSIS, createdAt);
    }

    private AiTaskResponse response() {
        return new AiTaskResponse(TASK_ID, null, null, AiTaskType.STORY_CONTEXT_ANALYSIS,
                AiTaskStatus.COMPLETED, Map.of(), null, 0, null, null,
                Instant.now(), null, null, null);
    }
}
