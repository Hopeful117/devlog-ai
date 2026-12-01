package com.hopeful117.devlogai.queryunderstanding.service;

import com.hopeful117.devlogai.ai.engine.client.AIEngineClient;
import com.hopeful117.devlogai.ai.engine.dto.QueryUnderstandingResponse;
import com.hopeful117.devlogai.aicredentialbinding.entity.AiCredentialBinding;
import com.hopeful117.devlogai.aicredentialbinding.service.AiEngineBindingClient;
import com.hopeful117.devlogai.aicredentialbinding.service.AiTaskExecutionAuthorizationService;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingExecution;
import com.hopeful117.devlogai.queryunderstanding.entity.QueryUnderstandingStatus;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.Instant;
import java.util.UUID;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class QueryUnderstandingExecutionServiceTest {
    @Mock QueryUnderstandingReservationService reservations;
    @Mock AiTaskExecutionAuthorizationService authorization;
    @Mock AiEngineBindingClient bindingClient;
    @Mock AIEngineClient aiEngineClient;
    @Mock com.hopeful117.devlogai.source.repository.SourceRepository sourceRepository;

    @Test
    void replayDoesNotTakeOverAnInFlightProviderCall() {
        QueryUnderstandingExecution execution = QueryUnderstandingExecution.builder()
                .id(UUID.randomUUID())
                .resolvedRevision("revision")
                .revisionSource("STORY_TARGET_COMMIT")
                .originalQuestion("Where is authorization enforced?")
                .questionDigest("q".repeat(64))
                .requestDigest("r".repeat(64))
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.PROCESSING)
                .deadlineAt(Instant.now().plusSeconds(30))
                .build();
        when(reservations.reserve(any(), any(), any(), any(), any(), any(), any(),
                any(), any(), any(), any())).thenReturn(execution);

        QueryUnderstandingExecutionService service = new QueryUnderstandingExecutionService(
                reservations, authorization, bindingClient, aiEngineClient, sourceRepository);
        ReflectionTestUtils.setField(service, "enabled", true);

        QueryUnderstandingExecutionService.QueryUnderstandingOutcome outcome = service.execute(
                null, null, null, "revision", "STORY_TARGET_COMMIT",
                "Where is authorization enforced?", "q".repeat(64), "r".repeat(64),
                "k".repeat(64), "s".repeat(64), null);

        assertThat(outcome.enriched()).isFalse();
        assertThat(outcome.fallbackCode()).isEqualTo("QUERY_UNDERSTANDING_IN_PROGRESS");
        verifyNoInteractions(authorization, bindingClient, aiEngineClient);
        verify(reservations, never()).claim(any());
    }

    @Test
    void completedAuxiliaryExecutionIsReplayedWithoutASecondProviderCall() {
        UUID executionId = UUID.randomUUID();
        AiCredentialBinding binding = AiCredentialBinding.builder().id(UUID.randomUUID()).build();
        QueryUnderstandingExecution reserved = QueryUnderstandingExecution.builder()
                .id(executionId)
                .resolvedRevision("revision")
                .revisionSource("STORY_TARGET_COMMIT")
                .originalQuestion("Where is authorization enforced?")
                .questionDigest("q".repeat(64))
                .requestDigest("r".repeat(64))
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.RESERVED)
                .deadlineAt(Instant.now().plusSeconds(30))
                .build();
        QueryUnderstandingExecution completed = QueryUnderstandingExecution.builder()
                .id(executionId)
                .status(QueryUnderstandingStatus.COMPLETED)
                .resultSnapshot(Map.of("reformulation", "Where is authorization enforced?",
                        "concepts", List.of("authorization boundary")))
                .build();
        when(reservations.complete(eq(executionId), any(), any())).thenReturn(completed);
        when(reservations.reserve(any(), any(), any(), any(), any(), any(), any(),
                any(), any(), any(), any())).thenReturn(reserved, completed);
        when(reservations.claim(executionId)).thenReturn(
                new QueryUnderstandingReservationService.ClaimResult(
                        java.util.Optional.of(reserved), true));
        when(authorization.authorizeAuxiliaryAndIssue(any(), any(), any()))
                .thenReturn(new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        binding, "chatgpt", "test-model", Map.of()));
        when(aiEngineClient.understandQuery(any(), any()))
                .thenReturn(new QueryUnderstandingResponse(
                        "Where is authorization enforced?", List.of("authorization boundary")));

        QueryUnderstandingExecutionService service = new QueryUnderstandingExecutionService(
                reservations, authorization, bindingClient, aiEngineClient, sourceRepository);
        ReflectionTestUtils.setField(service, "enabled", true);

        var first = service.execute(null, null, null, "revision", "STORY_TARGET_COMMIT",
                "Where is authorization enforced?", "q".repeat(64), "r".repeat(64),
                "k".repeat(64), "s".repeat(64), null);
        var replay = service.execute(null, null, null, "revision", "STORY_TARGET_COMMIT",
                "Where is authorization enforced?", "q".repeat(64), "r".repeat(64),
                "k".repeat(64), "s".repeat(64), null);

        assertThat(first.enriched()).isTrue();
        assertThat(replay.enriched()).isTrue();
        verify(aiEngineClient, times(1)).understandQuery(any(), any());
        verify(bindingClient, times(1)).register(eq(binding), any());
        verify(reservations, times(1)).complete(eq(executionId), any(), any());
    }

    @Test
    void lateProviderResponseCannotOverrideTimedOutExecutionAndReplayDoesNotCallAgain() throws Exception {
        UUID executionId = UUID.randomUUID();
        AiCredentialBinding binding = AiCredentialBinding.builder().id(UUID.randomUUID()).build();
        QueryUnderstandingExecution reserved = QueryUnderstandingExecution.builder()
                .id(executionId)
                .resolvedRevision("revision")
                .revisionSource("STORY_TARGET_COMMIT")
                .originalQuestion("Where is authorization enforced?")
                .questionDigest("q".repeat(64))
                .requestDigest("r".repeat(64))
                .correlationId(UUID.randomUUID())
                .status(QueryUnderstandingStatus.RESERVED)
                .deadlineAt(Instant.now().plusSeconds(5))
                .build();
        QueryUnderstandingExecution timedOut = QueryUnderstandingExecution.builder()
                .id(executionId)
                .status(QueryUnderstandingStatus.TIMED_OUT)
                .failureCode("QUERY_UNDERSTANDING_TIMEOUT")
                .deadlineAt(Instant.now().minusSeconds(1))
                .build();
        when(reservations.reserve(any(), any(), any(), any(), any(), any(), any(),
                any(), any(), any(), any())).thenReturn(reserved, timedOut);
        when(reservations.claim(executionId)).thenReturn(
                new QueryUnderstandingReservationService.ClaimResult(
                        java.util.Optional.of(reserved), true));
        when(authorization.authorizeAuxiliaryAndIssue(any(), any(), any()))
                .thenReturn(new AiTaskExecutionAuthorizationService.AuthorizedExecution(
                        binding, "chatgpt", "test-model", Map.of()));
        when(aiEngineClient.understandQuery(any(), any())).thenAnswer(invocation -> {
            Thread.sleep(120);
            return new QueryUnderstandingResponse(
                    "late result", List.of("late concept"));
        });
        when(reservations.complete(eq(executionId), any(), any())).thenReturn(timedOut);

        QueryUnderstandingExecutionService service = new QueryUnderstandingExecutionService(
                reservations, authorization, bindingClient, aiEngineClient, sourceRepository);
        ReflectionTestUtils.setField(service, "enabled", true);

        var first = service.execute(null, null, null, "revision", "STORY_TARGET_COMMIT",
                "Where is authorization enforced?", "q".repeat(64), "r".repeat(64),
                "k".repeat(64), "s".repeat(64), null);
        var replay = service.execute(null, null, null, "revision", "STORY_TARGET_COMMIT",
                "Where is authorization enforced?", "q".repeat(64), "r".repeat(64),
                "k".repeat(64), "s".repeat(64), null);

        assertThat(first.enriched()).isFalse();
        assertThat(first.fallbackCode()).isEqualTo("QUERY_UNDERSTANDING_TIMEOUT");
        assertThat(replay.enriched()).isFalse();
        assertThat(replay.fallbackCode()).isEqualTo("QUERY_UNDERSTANDING_TIMEOUT");
        verify(aiEngineClient, times(1)).understandQuery(any(), any());
        verify(reservations, times(1)).complete(eq(executionId), any(), any());
    }
}
