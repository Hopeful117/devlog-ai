package com.hopeful117.devlogai.storycontextanalysis.service;

import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultAcknowledgement;
import com.hopeful117.devlogai.ai.engine.dto.AiTaskResultRequest;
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

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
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
        AiTask task = aiTaskRepository.findById(aiTaskId)
                .orElseThrow(() -> new EntityNotFoundException("AI task", aiTaskId));
        if (task.getId() == null || !task.getId().equals(aiTaskId)) {
            metrics.increment("sca_digest_mismatch_total");
            throw new IllegalArgumentException("snapshotId must equal aiTaskId");
        }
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
            state.put("protocolTraceVersion", "story-context-investigation-trace/v1");
            state.put("protocolTraceStatus", "INCOMPLETE");
            state.put("protocolTraceIssue", "PROTOCOL_VALIDATION_FAILED");
            state.put("protocolEvents", List.of());
            task.setInvestigationState(state);
        }
    }

    private void persistValidatedInvestigationProtocol(
            AiTask task, AiTaskResultRequest request, Map<String, Object> protocol) {
        if (!protocol.keySet().equals(Set.of(
                "contractVersion", "aiTaskId", "executionId", "correlationId", "events"))) {
            throw new ConflictException("Investigation protocol trace fields are invalid");
        }
        if (!"story-context-investigation-trace/v1".equals(protocol.get("contractVersion"))
                || !task.getId().toString().equals(protocol.get("aiTaskId"))
                || !task.getCorrelationId().toString().equals(protocol.get("correlationId"))) {
            throw new ConflictException("Investigation protocol trace identity is invalid");
        }
        Map<String, Object> snapshot = task.getContextSnapshot();
        Map<String, Object> initial = map(snapshot == null ? null : snapshot.get("investigation"));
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
        Map<String, String> dispatchedCapabilities = new LinkedHashMap<>();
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
                    || !Set.of("PLAN", "ACTION_DISPATCHED", "ACTION_REJECTED", "FINAL", "TERMINAL")
                    .contains(eventType)) {
                throw new ConflictException("Investigation protocol trace ordering or event type is invalid");
            }
            if ("ACTION_DISPATCHED".equals(eventType)) {
                String actionId = event.get("actionId") instanceof String value ? value : null;
                String capability = event.get("capability") instanceof String value ? value : null;
                if (actionId == null || !coreActionIds.contains(actionId) || !observedActionIds.add(actionId)) {
                    throw new ConflictException("Investigation protocol trace action correlation is invalid");
                }
                if (!Set.of("SEARCH_EVIDENCE", "READ_EVIDENCE_RANGE").contains(capability)
                        || event.containsKey("stopReason") || event.containsKey("rejectionCode")) {
                    throw new ConflictException("Investigation protocol trace capability is invalid");
                }
                dispatchedCapabilities.put(actionId, capability);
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
            if (!"PLAN".equals(first.get("eventType"))
                    || !Set.of("FINAL", "TERMINAL").contains(last.get("eventType"))
                    || finalCount > 1 || terminalCount > 1 || finalCount + terminalCount == 0
                    || finalIndex >= 0 && terminalIndex >= 0 && finalIndex >= terminalIndex) {
                throw new ConflictException("Investigation protocol trace terminal ordering is invalid");
            }
        }
        state.put("protocolTraceVersion", "story-context-investigation-trace/v1");
        state.put("protocolTraceStatus", "RECEIVED");
        state.put("protocolEvents", events.stream().map(this::map).toList());
        if (request.investigationStopReason() != null) {
            state.put("stopReason", request.investigationStopReason());
        }
        task.setInvestigationState(state);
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
        if (request.investigationProviderElapsedMillis() == null
                || request.investigationProviderOutputTokens() == null
                || request.investigationProviderElapsedMillis() < accountedProviderElapsed
                || request.investigationProviderOutputTokens() < accountedProviderOutput) {
            throw new ConflictException("Investigation provider accounting totals are incomplete");
        }
        long outputTokens = 0;
        long elapsed = 0;
        for (int index = accounted; index < request.interactionTraces().size(); index++) {
            var trace = request.interactionTraces().get(index);
            if (trace.outputTokens() == null) {
                throw new ConflictException("Investigation provider output token measurement is missing");
            }
            outputTokens = add(outputTokens, trace.outputTokens());
            elapsed = add(elapsed, trace.durationMs());
        }
        if (outputTokens != request.investigationProviderOutputTokens() - accountedProviderOutput
                || elapsed != request.investigationProviderElapsedMillis() - accountedProviderElapsed) {
            throw new ConflictException("Investigation provider accounting does not match interaction traces");
        }
        long providerOutput = request.investigationProviderOutputTokens();
        long elapsedTotal = add(number(usage, "elapsedMillis"), elapsed);
        if (providerOutput > number(budget, "maximumProviderOutputTokens")
                || elapsedTotal > number(budget, "maximumElapsedMillis")) {
            throw new ConflictException("Investigation final provider generation exceeds the remaining budget");
        }
        usage.put("providerOutputTokens", providerOutput);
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
