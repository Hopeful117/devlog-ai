package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultAcknowledgement;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultStatus;
import com.hopeful117.devlogai.ai.engine.service.AiTaskResultService;
import com.hopeful117.devlogai.ai.task.entity.AiTask;
import com.hopeful117.devlogai.ai.task.repository.AiTaskRepository;
import com.hopeful117.devlogai.shared.exception.EntityNotFoundException;
import com.hopeful117.devlogai.storycontextanalysis.usecase.ContextLossLedger;
import com.hopeful117.devlogai.shared.exception.ConflictException;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.Set;

/** Dedicated SCA transport facade. Domain callback validation remains shared Core logic. */
@Service
@RequiredArgsConstructor
public class StoryContextAgentCallbackFacade {
    private final AiTaskRepository aiTaskRepository;
    private final AiTaskResultService aiTaskResultService;
    private final StoryContextAgentMetrics metrics;
    private final ObjectMapper objectMapper;

    @Transactional
    public AiTaskResultAcknowledgement callback(UUID aiTaskId, AiTaskResultRequest request) {
        request.validateCallbackContract();
        request.interactionTraces().forEach(trace -> {
            if ("PROVIDER_INCOMPLETE".equals(trace.failureCategory())) {
                metrics.increment("sca_provider_incomplete_total");
            } else if ("PARSING_FAILED".equals(trace.validationStatus())) {
                metrics.increment("sca_parsing_failure_total");
            } else if ("VALIDATION_FAILED".equals(trace.validationStatus())) {
                metrics.increment("sca_validation_failure_total");
            }
        });
        AiTask task = aiTaskRepository.findByIdForUpdate(aiTaskId)
                .orElseThrow(() -> new EntityNotFoundException("AI task", aiTaskId));
        if (task.getId() == null || !task.getId().equals(aiTaskId)) {
            metrics.increment("sca_digest_mismatch_total");
            throw new IllegalArgumentException("snapshotId must equal aiTaskId");
        }
        if (!task.getStatus().isTerminal()) StoryContextTemporalEnvelope.requireLive(task, Instant.now());
        persistEvaluationAccounting(task, request);
        accountFinalInvestigationGeneration(task, request);
        persistInvestigationProtocol(task, request);
        try {
            AiTaskResultAcknowledgement acknowledgement =
                    aiTaskResultService.handle(task.getCorrelationId(), request);
            updateLossAccounting(task, request);
            aiTaskRepository.save(task);
            if (acknowledgement.duplicate()) {
                metrics.increment("sca_idempotent_retry_total");
                metrics.increment("sca_duplicate_terminal_total");
            }
            return acknowledgement;
        } catch (RuntimeException exception) {
            String message = exception.getMessage();
            if (message != null && message.toLowerCase(java.util.Locale.ROOT).contains("digest")) {
                metrics.increment("sca_digest_mismatch_total");
            }
            if (message != null && (message.contains("grounding") || message.contains("evidence"))) {
                metrics.increment("sca_grounding_rejection_total");
            }
            throw exception;
        }
    }

    private void persistEvaluationAccounting(AiTask task, AiTaskResultRequest request) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        Map<String, Object> q1 = snapshot == null ? Map.of() : map(snapshot.get("q1Evaluation"));
        Map<String, Object> accounting = request.evaluationAccounting();
        if (q1.isEmpty()) {
            if (accounting != null) {
                throw new ConflictException("Evaluation accounting is not authorized for this task");
            }
            return;
        }
        Object contract = q1.get("contract");
        if (!(contract instanceof String contractId)
                || !Set.of("devlog-ai-q1-technical-budgets-v1",
                "devlog-ai-q1-technical-budgets-v2").contains(contractId)
                || accounting == null || !contractId.equals(accounting.get("contract"))) {
            throw new ConflictException("Q1 evaluation accounting is missing or malformed");
        }
        Map<String, Object> budget = map(q1.get("technicalBudgets"));
        if (!budget.equals(accounting.get("budget"))) {
            throw new ConflictException("Q1 evaluation accounting budget does not match the authorized budget");
        }
        long generations = number(accounting, "generations");
        long modelTurns = number(accounting, "modelTurns");
        long calls = number(accounting, "providerCalls");
        long retries = number(accounting, "providerRetries");
        long network = number(accounting, "networkAttempts");
        long operations = number(accounting, "toolOrActionOperations");
        if (generations != request.interactionTraces().size() || modelTurns != generations
                || calls < modelTurns || retries != calls - modelTurns
                || network > calls || modelTurns > number(budget, "maxModelTurns")
                || calls > number(budget, "maxProviderCalls")
                || operations > number(budget, "maxToolOrActionOperations")) {
            throw new ConflictException("Q1 evaluation accounting counters are inconsistent or exceed budget");
        }
        long dispatchedActions = request.investigationProtocol() == null ? 0
                : mapList(request.investigationProtocol().get("events")).stream()
                .filter(event -> "ACTION_DISPATCHED".equals(event.get("eventType"))).count();
        if (operations != dispatchedActions) {
            throw new ConflictException("Q1 action-operation accounting does not match protocol events");
        }
        Object measured = accounting.get("providerOutputTokens");
        String measurement = String.valueOf(accounting.get("providerOutputTokenMeasurement"));
        if ("MEASURED".equals(measurement) || "DETERMINISTIC_TEST_FIXTURE".equals(measurement)) {
            long traceOutput = 0;
            for (var trace : request.interactionTraces()) {
                if (trace.outputTokens() == null) {
                    throw new ConflictException("Q1 output accounting is marked measured but a trace is unknown");
                }
                traceOutput = add(traceOutput, trace.outputTokens());
            }
            if (!(measured instanceof Number value) || value.longValue() != traceOutput) {
                throw new ConflictException("Q1 output accounting does not match interaction traces");
            }
        } else if (!"UNKNOWN".equals(measurement) || measured != null) {
            throw new ConflictException("Q1 output accounting measurement status is invalid");
        }
        long elapsed = number(accounting, "elapsedMillis");
        if (elapsed > number(budget, "maxWallClockSeconds") * 1000) {
            throw new ConflictException("Q1 elapsed time exceeds the evaluation deadline");
        }
        String executionMode = String.valueOf(accounting.get("providerExecutionMode"));
        String providerIdentity = String.valueOf(accounting.get("providerIdentity"));
        if ("IN_PROCESS_TEST_DOUBLE".equals(executionMode)) {
            if (network != 0 || !providerIdentity.contains("mock")
                    && !providerIdentity.contains("scripted")) {
                throw new ConflictException("Q1 in-process provider accounting is inconsistent");
            }
        } else if (!"NETWORK_PROVIDER".equals(executionMode) || network < calls) {
            throw new ConflictException("Q1 network provider accounting is inconsistent");
        }
        Map<String, Object> executionState = map(task.getInvestigationState());
        executionState.put("q1EvaluationAccounting", new LinkedHashMap<>(accounting));
        task.setInvestigationState(executionState);
    }

    private void persistInvestigationProtocol(AiTask task, AiTaskResultRequest request) {
        Map<String, Object> protocol = request.investigationProtocol();
        if (protocol == null) return; // Old callback payloads remain compatible.
        try {
            persistValidatedInvestigationProtocol(task, request, protocol);
        } catch (RuntimeException invalidTrace) {
            // Trace data is observability, not business authority. Preserve the
            // terminal callback while refusing to project any invalid event.
            Map<String, Object> state = map(task.getInvestigationState());
            if (state.isEmpty() && task.getContextSnapshot() != null) {
                state = map(task.getContextSnapshot().get("investigation"));
            }
            state.put("protocolTraceVersion", traceVersion(task));
            state.put("protocolTraceStatus", "INCOMPLETE");
            state.put("protocolTraceIssue", "PROTOCOL_VALIDATION_FAILED");
            state.put("protocolEvents", List.of());
            task.setInvestigationState(state);
        }
    }

    private void persistValidatedInvestigationProtocol(
            AiTask task, AiTaskResultRequest request, Map<String, Object> protocol) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        Map<String, Object> initial = map(snapshot == null ? null : snapshot.get("investigation"));
        boolean v3 = "story-context-agent-protocol/v3".equals(initial.get("protocolVersion"));
        Set<String> requiredProtocolFields = Set.of(
                "contractVersion", "aiTaskId", "executionId", "correlationId", "events");
        if (!protocol.keySet().containsAll(requiredProtocolFields)
                || !Set.of("contractVersion", "aiTaskId", "executionId", "correlationId", "events",
                "serializationAccounting", "attemptAccounting").containsAll(protocol.keySet())
                || !v3 && (protocol.containsKey("serializationAccounting")
                || protocol.containsKey("attemptAccounting"))) {
            throw new ConflictException("Investigation protocol trace fields are invalid");
        }
        String expectedTraceVersion = v3 ? "story-context-investigation-trace/v2"
                : "story-context-investigation-trace/v1";
        if (!expectedTraceVersion.equals(protocol.get("contractVersion"))
                || !task.getId().toString().equals(protocol.get("aiTaskId"))
                || !task.getCorrelationId().toString().equals(protocol.get("correlationId"))) {
            throw new ConflictException("Investigation protocol trace identity is invalid");
        }
        Map<String, Object> state = map(task.getInvestigationState());
        if (state.isEmpty()) state = initial;
        if (initial.containsKey("budget")) state.put("budget", initial.get("budget"));
        // The context snapshot is the initial, immutable budget projection. Core
        // action execution updates the authoritative cumulative usage on the
        // task investigation state; do not roll that usage back to its initial
        // zero values when persisting the agent's final protocol trace.
        if (!state.containsKey("usage") && initial.containsKey("usage")) {
            state.put("usage", initial.get("usage"));
        }
        if (initial.containsKey("stopReason")) state.put("stopReason", initial.get("stopReason"));
        if (!String.valueOf(state.get("executionId")).equals(String.valueOf(protocol.get("executionId")))) {
            throw new ConflictException("Investigation protocol trace execution is invalid");
        }
        Object rawEvents = protocol.get("events");
        if (!(rawEvents instanceof List<?> events) || events.size() > 256) {
            throw new ConflictException("Investigation protocol trace event list is invalid");
        }
        Set<String> coreActionIds = mapList(state.get("actions")).stream()
                .map(action -> action.get("actionId"))
                .filter(String.class::isInstance).map(String.class::cast)
                .collect(java.util.stream.Collectors.toSet());
        Set<String> observedActionIds = new java.util.HashSet<>();
        Set<String> rejectedActionIds = new java.util.HashSet<>();
        Map<String, String> proposedCapabilities = new LinkedHashMap<>();
        Map<String, String> dispatchedCapabilities = new LinkedHashMap<>();
        Map<String, String> skippedCapabilities = new LinkedHashMap<>();
        boolean temporal = StoryContextTemporalEnvelope.enabled(task);
        Set<String> terminalReasons = Set.of("COMPLETED", "SUFFICIENT_EVIDENCE", "BUDGET_EXHAUSTED",
                "NO_RELEVANT_EVIDENCE", "REVISION_INVALID", "ACTION_REJECTED",
                "PROVIDER_INCOMPLETE", "VALIDATION_FAILED");
        for (int index = 0; index < events.size(); index++) {
            Map<String, Object> event = map(events.get(index));
            Object sequenceValue = event.get("sequence");
            String eventType = event.get("eventType") instanceof String value ? value : null;
            if (!Set.of("sequence", "eventType", "actionId", "capability", "rejectionCode", "stopReason")
                    .containsAll(event.keySet())
                    || !(sequenceValue instanceof Number sequence)
                    || sequence.doubleValue() != index
                    || !(Set.of("PLAN", "ACTION_DISPATCHED", "ACTION_REJECTED", "FINAL", "TERMINAL")
                    .contains(eventType) || v3 && "ACTION_PROPOSED".equals(eventType)
                    || temporal && "ACTION_SKIPPED".equals(eventType))) {
                throw new ConflictException("Investigation protocol trace ordering or event type is invalid");
            }
            if (v3 && "PLAN".equals(eventType)) {
                throw new ConflictException("Protocol v3 must record the first FINAL or ACTION decision, not a PLAN");
            }
            if ("ACTION_DISPATCHED".equals(eventType)) {
                String actionId = event.get("actionId") instanceof String value ? value : null;
                String capability = event.get("capability") instanceof String value ? value : null;
                if (actionId == null || !coreActionIds.contains(actionId) || skippedCapabilities.containsKey(actionId)
                        || !observedActionIds.add(actionId)) {
                    throw new ConflictException("Investigation protocol trace action correlation is invalid");
                }
                if (!Set.of("SEARCH_EVIDENCE", "READ_EVIDENCE_RANGE").contains(capability)
                        || event.containsKey("stopReason") || event.containsKey("rejectionCode")) {
                    throw new ConflictException("Investigation protocol trace capability is invalid");
                }
                dispatchedCapabilities.put(actionId, capability);
            } else if ("ACTION_SKIPPED".equals(eventType)) {
                String actionId = event.get("actionId") instanceof String value ? value : null;
                String capability = event.get("capability") instanceof String value ? value : null;
                if (actionId == null || capability == null || coreActionIds.contains(actionId)
                        || !capability.equals(proposedCapabilities.get(actionId))
                        || skippedCapabilities.putIfAbsent(actionId, capability) != null
                        || !"BUDGET_EXHAUSTED".equals(event.get("stopReason"))
                        || event.containsKey("rejectionCode")) {
                    throw new ConflictException("Investigation skipped action correlation is invalid");
                }
            } else if ("ACTION_PROPOSED".equals(eventType)) {
                String actionId = event.get("actionId") instanceof String value ? value : null;
                String capability = event.get("capability") instanceof String value ? value : null;
                if (!v3 || actionId == null
                        || proposedCapabilities.putIfAbsent(actionId, capability) != null
                        || !Set.of("SEARCH_EVIDENCE", "READ_EVIDENCE_RANGE").contains(capability)
                        || event.containsKey("stopReason") || event.containsKey("rejectionCode")) {
                    throw new ConflictException("Investigation protocol proposed action correlation is invalid");
                }
            } else if ("ACTION_REJECTED".equals(eventType)) {
                String actionId = event.get("actionId") instanceof String value ? value : null;
                String rejectionCode = event.get("rejectionCode") instanceof String value ? value : null;
                if (actionId == null || !observedActionIds.contains(actionId)
                        || !rejectedActionIds.add(actionId)
                        || !java.util.Objects.equals(dispatchedCapabilities.get(actionId), event.get("capability"))
                        || event.containsKey("rejectionCode")
                        && (rejectionCode == null || rejectionCode.isBlank() || rejectionCode.length() > 100)
                        || event.containsKey("stopReason")) {
                    throw new ConflictException("Investigation protocol rejection correlation is invalid");
                }
            } else if ("FINAL".equals(eventType) || "TERMINAL".equals(eventType)) {
                if (event.containsKey("actionId") || event.containsKey("capability")
                        || event.containsKey("rejectionCode")
                        || !(event.get("stopReason") instanceof String reason)
                        || !terminalReasons.contains(reason)) {
                    throw new ConflictException("Investigation protocol trace terminal event is invalid");
                }
            } else if (event.containsKey("actionId") || event.containsKey("capability")
                    || event.containsKey("rejectionCode")
                    || event.containsKey("stopReason")) {
                throw new ConflictException("Investigation protocol trace contains unexpected action fields");
            }
        }
        if (!events.isEmpty()) {
            Map<String, Object> first = map(events.getFirst());
            Map<String, Object> last = map(events.getLast());
            long finalCount = events.stream().filter(value ->
                    "FINAL".equals(map(value).get("eventType"))).count();
            long terminalCount = events.stream().filter(value ->
                    "TERMINAL".equals(map(value).get("eventType"))).count();
            int finalIndex = -1;
            int terminalIndex = -1;
            for (int index = 0; index < events.size(); index++) {
                String type = map(events.get(index)).get("eventType") instanceof String text ? text : "";
                if ("FINAL".equals(type)) finalIndex = index;
                if ("TERMINAL".equals(type)) terminalIndex = index;
            }
            boolean validFirst = v3
                    ? Set.of("ACTION_PROPOSED", "FINAL", "TERMINAL").contains(first.get("eventType"))
                    : "PLAN".equals(first.get("eventType"));
            boolean terminalEventOnlyAtEnd = (finalIndex < 0 || finalIndex == events.size() - 1)
                    && (terminalIndex < 0 || terminalIndex == events.size() - 1);
            if (!validFirst
                    || !Set.of("FINAL", "TERMINAL").contains(last.get("eventType"))
                    || finalCount > 1 || terminalCount > 1 || finalCount + terminalCount == 0
                    || !terminalEventOnlyAtEnd
                    || finalIndex >= 0 && terminalIndex >= 0 && finalIndex >= terminalIndex) {
                throw new ConflictException("Investigation protocol trace terminal ordering is invalid");
            }
        }
        Map<String, String> handledCapabilities = new LinkedHashMap<>(dispatchedCapabilities);
        handledCapabilities.putAll(skippedCapabilities);
        if (v3 && (!proposedCapabilities.entrySet().containsAll(handledCapabilities.entrySet())
                || !events.isEmpty()
                && "FINAL".equals(map(events.getLast()).get("eventType"))
                && !proposedCapabilities.equals(handledCapabilities))) {
            throw new ConflictException("Core dispatches do not match proposed v3 actions");
        }
        state.put("protocolTraceVersion", expectedTraceVersion);
        state.put("protocolTraceStatus", "RECEIVED");
        state.put("protocolEvents", events.stream().map(this::map).toList());
        if (protocol.containsKey("serializationAccounting")) {
            state.put("serializationAccounting", validateSerializationAccounting(
                    protocol.get("serializationAccounting")));
        }
        if (protocol.containsKey("attemptAccounting")) {
            state.put("attemptAccounting", validateAttemptAccounting(protocol.get("attemptAccounting")));
        }
        if (request.investigationStopReason() != null) {
            state.put("stopReason", request.investigationStopReason());
        }
        task.setInvestigationState(state);
    }

    private Map<String, Object> validateSerializationAccounting(Object raw) {
        Map<String, Object> accounting = map(raw);
        if (!accounting.keySet().equals(Set.of(
                "measure", "measurementStatus", "perGeneration", "cumulative"))
                || !"SERIALIZED_PROMPT_UTF8_BYTES".equals(accounting.get("measure"))) {
            throw new ConflictException("Investigation serialization accounting is invalid");
        }
        String status = accounting.get("measurementStatus") instanceof String value ? value : null;
        if ("UNKNOWN".equals(status)) {
            if (accounting.get("perGeneration") != null || accounting.get("cumulative") != null) {
                throw new ConflictException("Unknown serialization accounting must remain null");
            }
            return accounting;
        }
        if (!"MEASURED".equals(status) || !(accounting.get("perGeneration") instanceof List<?> values)
                || values.isEmpty() || values.size() > 256
                || !(accounting.get("cumulative") instanceof Number cumulative)) {
            throw new ConflictException("Investigation serialization accounting is incomplete");
        }
        long sum = 0;
        try {
            for (Object value : values) {
                if (!(value instanceof Number number) || number.doubleValue() != number.longValue()
                        || number.longValue() < 0) {
                    throw new ConflictException("Investigation serialized prompt measurement is invalid");
                }
                sum = Math.addExact(sum, number.longValue());
            }
        } catch (ArithmeticException exception) {
            throw new ConflictException("Investigation serialized prompt accounting overflowed");
        }
        if (cumulative.doubleValue() != sum) {
            throw new ConflictException("Cumulative serialized prompt bytes do not match per-generation values");
        }
        return accounting;
    }

    private Map<String, Object> validateAttemptAccounting(Object raw) {
        Map<String, Object> accounting = map(raw);
        Set<String> names = Set.of(
                "logicalGenerations", "providerCalls", "providerRetries", "networkAttempts",
                "oauthRefreshAttempts", "callbackAttempts", "providerElapsedMillis",
                "coreActionRoundTripElapsedMillis", "cumulativeElapsedMillis",
                "providerInputTokens", "providerOutputTokens");
        if (!accounting.keySet().equals(names)) {
            throw new ConflictException("Investigation attempt accounting fields are invalid");
        }
        for (String name : names) {
            Map<String, Object> metric = map(accounting.get(name));
            if (!metric.keySet().equals(Set.of("value", "measurementStatus"))) {
                throw new ConflictException("Investigation attempt accounting metric is invalid");
            }
            String status = metric.get("measurementStatus") instanceof String value ? value : null;
            Object value = metric.get("value");
            if ("UNKNOWN".equals(status)) {
                if (value != null) {
                    throw new ConflictException("Unknown investigation attempt metric must remain null");
                }
            } else if (!(status instanceof String)
                    || !Set.of("MEASURED", "DETERMINISTIC_TEST_FIXTURE").contains(status)
                    || !(value instanceof Number number) || number.doubleValue() < 0
                    || number.doubleValue() != number.longValue()) {
                throw new ConflictException("Investigation attempt metric measurement is invalid");
            }
        }
        return accounting;
    }

    private String traceVersion(AiTask task) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        Map<String, Object> investigation = map(snapshot == null ? null : snapshot.get("investigation"));
        return "story-context-agent-protocol/v3".equals(investigation.get("protocolVersion"))
                ? "story-context-investigation-trace/v2"
                : "story-context-investigation-trace/v1";
    }

    private List<Map<String, Object>> mapList(Object value) {
        if (!(value instanceof List<?> values)) return List.of();
        return values.stream().map(this::map).toList();
    }

    @SuppressWarnings("unchecked")
    private void accountFinalInvestigationGeneration(AiTask task, AiTaskResultRequest request) {
        if (task.getStatus().isTerminal()) {
            return;
        }
        Map<String, Object> snapshot = task.getContextSnapshot();
        if (snapshot == null || !(snapshot.get("investigation") instanceof Map<?, ?> raw)) return;
        Map<String, Object> initial = new LinkedHashMap<>();
        raw.forEach((key, value) -> { if (key instanceof String name) initial.put(name, value); });
        if (!Boolean.TRUE.equals(initial.get("initialized"))) return;
        Map<String, Object> investigation = map(task.getInvestigationState());
        if (investigation.isEmpty()) investigation = initial;
        Map<String, Object> usage = map(investigation.get("usage"));
        Map<String, Object> budget = map(initial.get("budget"));
        int accounted = Math.toIntExact(number(investigation, "accountedProviderGenerationCount"));
        if (accounted < 0 || accounted > request.interactionTraces().size()) {
            throw new ConflictException("Investigation provider generation accounting boundary is invalid");
        }
        if (request.investigationProviderGenerationCount() == null
                || request.investigationProviderGenerationCount() != request.interactionTraces().size()) {
            throw new ConflictException("Investigation provider generation count is incomplete");
        }
        long accountedProviderElapsed = number(investigation, "accountedProviderElapsedMillis");
        long accountedProviderOutput = number(usage, "providerOutputTokens");
        boolean timedOutWithUnknownOutput = StoryContextTemporalEnvelope.enabled(task)
                && request.status() == AiTaskResultStatus.FAILED && request.error() != null
                && "INVESTIGATION_LOGICAL_DEADLINE_EXCEEDED".equals(request.error().code())
                && request.investigationProviderOutputTokens() == null;
        if (request.investigationProviderElapsedMillis() == null
                || request.investigationProviderElapsedMillis() < accountedProviderElapsed
                || !timedOutWithUnknownOutput && (request.investigationProviderOutputTokens() == null
                || request.investigationProviderOutputTokens() < accountedProviderOutput)) {
            throw new ConflictException("Investigation provider accounting totals are incomplete");
        }
        long outputTokens = 0;
        long elapsed = 0;
        boolean hasUnknownOutput = false;
        for (int index = accounted; index < request.interactionTraces().size(); index++) {
            var trace = request.interactionTraces().get(index);
            if (trace.outputTokens() == null) {
                if (!timedOutWithUnknownOutput
                        || !"INVESTIGATION_LOGICAL_DEADLINE_EXCEEDED".equals(trace.failureCode())
                        || index != request.interactionTraces().size() - 1) {
                    throw new ConflictException("Investigation provider output token measurement is missing");
                }
                hasUnknownOutput = true;
            } else {
                outputTokens = add(outputTokens, trace.outputTokens());
            }
            elapsed = add(elapsed, trace.durationMs());
        }
        if (timedOutWithUnknownOutput != hasUnknownOutput
                || !timedOutWithUnknownOutput
                && outputTokens != request.investigationProviderOutputTokens() - accountedProviderOutput
                || elapsed != request.investigationProviderElapsedMillis() - accountedProviderElapsed) {
            throw new ConflictException("Investigation provider accounting does not match interaction traces");
        }
        long providerOutput = add(accountedProviderOutput, outputTokens);
        long elapsedTotal = add(number(usage, "elapsedMillis"), elapsed);
        if (providerOutput > number(budget, "maximumProviderOutputTokens")
                || elapsedTotal > number(budget, "maximumElapsedMillis")) {
            throw new ConflictException("Investigation final provider generation exceeds the remaining budget");
        }
        usage.put("providerOutputTokens", providerOutput);
        if (hasUnknownOutput) investigation.put("providerOutputMeasurementStatus", "UNKNOWN");
        usage.put("elapsedMillis", elapsedTotal);
        investigation.put("usage", usage);
        investigation.put("accountedProviderGenerationCount", request.interactionTraces().size());
        investigation.put("accountedProviderElapsedMillis", request.investigationProviderElapsedMillis());
        if (request.investigationStopReason() == null
                || !Set.of("COMPLETED", "SUFFICIENT_EVIDENCE", "BUDGET_EXHAUSTED",
                "NO_RELEVANT_EVIDENCE", "REVISION_INVALID", "ACTION_REJECTED",
                "PROVIDER_INCOMPLETE", "VALIDATION_FAILED").contains(request.investigationStopReason())) {
            throw new ConflictException("Investigation final stop reason is required");
        }
        investigation.put("stopReason", request.investigationStopReason());
        task.setInvestigationState(investigation);
    }

    private Map<String, Object> map(Object value) {
        if (!(value instanceof Map<?, ?> raw)) return new LinkedHashMap<>();
        Map<String, Object> result = new LinkedHashMap<>();
        raw.forEach((key, item) -> { if (key instanceof String name) result.put(name, item); });
        return result;
    }

    private long number(Map<String, Object> value, String key) {
        Object item = value.get(key);
        return item instanceof Number number ? number.longValue() : 0;
    }

    private long add(long left, long right) {
        try { return Math.addExact(left, right); }
        catch (ArithmeticException exception) { throw new ConflictException("Investigation budget accounting overflowed"); }
    }

    @SuppressWarnings("unchecked")
    private void updateLossAccounting(AiTask task, AiTaskResultRequest request) {
        Map<String, Object> snapshot = task.getContextSnapshot();
        if (snapshot == null || !(snapshot.get("lossAccounting") instanceof Map<?, ?> rawLedger)) return;
        Map<String, Object> ledgerMap = new LinkedHashMap<>();
        rawLedger.forEach((key, value) -> {
            if (key instanceof String stringKey) ledgerMap.put(stringKey, value);
        });
        ContextLossLedger ledger = objectMapper.convertValue(ledgerMap, ContextLossLedger.class);
        String status = request.status().name();
        boolean incomplete = request.interactionTraces().stream()
                .anyMatch(trace -> "PROVIDER_INCOMPLETE".equals(trace.failureCategory())
                        || "INCOMPLETE".equals(trace.providerStatus()));
        if (incomplete) status = "INCOMPLETE";
        // Interaction traces prove provider execution, not which projected references
        // were visible. Keep per-reference visibility explicitly unknown until the
        // callback contract carries that attribution.
        int visibleCount = 0;
        Map<String, Object> details = new LinkedHashMap<>();
        details.put("traceCount", request.interactionTraces().size());
        details.put("visibilityEvidence", "NOT_EXPOSED_BY_CALLBACK_CONTRACT");
        details.put("validationStatuses", request.interactionTraces().stream()
                .map(trace -> trace.validationStatus()).distinct().sorted().toList());
        details.put("incompleteReasons", request.interactionTraces().stream()
                .map(trace -> trace.incompleteReason()).filter(value -> value != null && !value.isBlank())
                .distinct().sorted().toList());
        ContextLossLedger updated = ledger.withProviderOutcome(status, visibleCount, details, objectMapper);
        Map<String, Object> executionState = map(task.getInvestigationState());
        executionState.put("lossAccounting", objectMapper.convertValue(updated, Map.class));
        executionState.put("providerOutcome", updated.providerOutcome());
        task.setInvestigationState(executionState);
    }

}
