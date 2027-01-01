from datetime import datetime, timezone
import asyncio
from dataclasses import replace
import hashlib
import json
import logging
import time
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ValidationError

from app.clients.core_callback_client import CoreCallbackClient
from app.models.ai_task import AiTaskType
from app.models.proposal import AiTaskResultStatus
from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder
from app.prompts.reference_aliases import resolve_reference_aliases
from app.providers.base import LlmProvider, Prompt
from app.schemas.ai_task import AiTaskSubmissionRequest
from app.schemas.ai_task_result import (
    AiTaskResultError,
    AiTaskResultRequest,
    PromptExecutionMetadata,
)
from app.schemas.story_context_analysis import (
    CausalEvidenceBasis,
    CausalClassification,
    CausalEvidenceRole,
    StoryContextAnalysisResult,
    ClassificationEntry,
    OutputClassification,
    RelationType,
    maximum_defensible_classification,
    CausalAssessment,
    ProviderStoryContextAnalysisResult,
    provider_result_to_internal,
    StoryAgentFollowUpResult,
)
from app.schemas.story_context_investigation import (
    INVESTIGATION_PROTOCOL_V3,
    INVESTIGATION_PROTOCOL_VERSION,
    InvestigationCapabilityResult,
    InvestigationActionDecision,
    InvestigationDecisionResponse,
    InvestigationFinalDecision,
    InvestigationPlanDecision,
)
from app.services.interaction_trace import InteractionTraceCollector
from app.core.story_context_timing import (
    InvestigationTiming, LogicalDeadlineExceeded, logical_operation, require_time,
)


class StoryContextAnalysisOutputValidationError(ValueError):
    failure_category = "STRUCTURAL_CONTRACT_ERROR"
    failure_code = "STRUCTURAL_CONTRACT_ERROR"
    retryable = True


class StoryContextAnalysisGroundingError(StoryContextAnalysisOutputValidationError):
    failure_category = "GROUNDING_ERROR"
    failure_code = "GROUNDING_OTHER"


class StoryContextAnalysisDeterministicGroundingError(StoryContextAnalysisGroundingError):
    retryable = False


class StoryContextAnalysisUnknownReferenceError(StoryContextAnalysisGroundingError):
    failure_code = "GROUNDING_UNKNOWN_REFERENCE"


class StoryContextAnalysisRequestedFileScopeError(StoryContextAnalysisGroundingError):
    failure_code = "GROUNDING_REQUESTED_FILE_SCOPE"


class StoryContextAnalysisRelationTypeError(StoryContextAnalysisGroundingError):
    failure_code = "GROUNDING_RELATION_TYPE"


class StoryContextAnalysisCausalSupportError(StoryContextAnalysisGroundingError):
    failure_code = "GROUNDING_CAUSAL_SUPPORT"


class StoryContextAnalysisMissingEvidenceError(StoryContextAnalysisGroundingError):
    failure_code = "GROUNDING_MISSING_EVIDENCE"


class StoryContextAnalysisContractGroundingError(StoryContextAnalysisDeterministicGroundingError):
    failure_code = "GROUNDING_CONTRACT_INVALID"


class StoryContextAnalysisMappingGroundingError(StoryContextAnalysisDeterministicGroundingError):
    failure_code = "GROUNDING_MAPPING_INVALID"


class StoryContextAnalysisSemanticSupportError(StoryContextAnalysisOutputValidationError):
    failure_category = "SEMANTIC_SUPPORT_ERROR"
    failure_code = "SEMANTIC_SUPPORT_ERROR"


# Findings that express relationships and must have relationType
RELATIONSHIP_BEARING_FINDING_TYPES = {
    "architecture_findings",
    "decision_findings",
    "historical_context",
    "impacted_component_findings",
}

VALID_RELATION_TYPES = {rt.value for rt in RelationType}


logger = logging.getLogger(__name__)


class _InvestigationTerminal(ValueError):
    retryable = False

    def __init__(self, code: str, detail: str | None = None) -> None:
        self.code = code
        super().__init__(detail or code)


class StoryContextAnalysisGenerationService:
    def __init__(
        self,
        provider: LlmProvider,
        prompt_builder: StoryContextAnalysisPromptBuilder,
        callback_client: CoreCallbackClient,
        *,
        generation_limit: float | None = None,
    ) -> None:
        self._provider = provider
        self._prompt_builder = prompt_builder
        self._callback_client = callback_client
        self._generation_limit = generation_limit

    @property
    def provider(self) -> LlmProvider:
        return self._provider

    async def process(
        self,
        submission: AiTaskSubmissionRequest,
        external_job_id: UUID,
    ) -> None:
        if self._investigation_enabled(submission):
            await self._process_investigation(submission, external_job_id)
            return
        try:
            prompt = self._prompt_builder.build(submission)
        except ValueError as intent_error:
            await self._send_failure(
                submission, external_job_id,
                getattr(intent_error, "code", "PROMPT_CONSTRUCTION_FAILED"),
                intent_error,
            )
            return
        traces = InteractionTraceCollector(self._provider, submission)

        try:
            output = await self._generate_and_validate(
                prompt, submission.selected_knowledge, submission.grounding_contract or {}, traces
            )
        except (ValidationError, StoryContextAnalysisOutputValidationError, ValueError) as error:
            if not getattr(error, "retryable", True):
                await self._send_failure(
                    submission, external_job_id, self._callback_error_code(error), error, prompt, traces
                )
                return
            corrective_prompt = self._prompt_builder.corrective_retry(prompt, error)
            traces.retry(error)
            try:
                output = await self._generate_and_validate(
                    corrective_prompt, submission.selected_knowledge, submission.grounding_contract or {}, traces
                )
                prompt = corrective_prompt
            except (ValidationError, StoryContextAnalysisOutputValidationError, ValueError) as retry_error:
                await self._send_failure(
                    submission, external_job_id, self._callback_error_code(retry_error), retry_error,
                    corrective_prompt, traces
                )
                return
            except Exception as provider_error:
                await self._send_failure(
                    submission, external_job_id, self._callback_error_code(provider_error, "LLM_PROVIDER_ERROR"),
                    provider_error, corrective_prompt, traces
                )
                return
        except Exception as provider_error:
            await self._send_failure(
                submission, external_job_id, self._callback_error_code(provider_error, "LLM_PROVIDER_ERROR"),
                provider_error, prompt, traces
            )
            return

        if isinstance(output, StoryContextAnalysisResult):
            output = self._apply_execution_provenance(output, prompt)

        logger.info(
            "Story context analysis generation completed promptVersion=%s promptDigest=%s provider=%s model=%s",
            prompt.prompt_version, prompt.content_digest, self._provider.provider_name,
            self._provider.model_identifier,
        )

        follow_up = self._is_follow_up(submission)
        await self._callback_client.send_result(
            submission.ai_task_id,
            submission.correlation_id,
            AiTaskResultRequest(
                correlation_id=submission.correlation_id,
                external_job_id=str(external_job_id),
                status=AiTaskResultStatus.COMPLETED,
                completed_at=datetime.now(timezone.utc),
                proposals=[],
                error=None,
                prompt_execution=PromptExecutionMetadata(
                    prompt_version=prompt.prompt_version,
                    provider=self._provider.provider_name,
                    model_identifier=self._provider.model_identifier,
                    prompt_content_digest=prompt.content_digest,
                    context_digest=prompt.traceability.context_digest,
                    selection_digest=prompt.traceability.selection_digest,
                    projection_digest=prompt.traceability.projection_digest,
                    projection_version=prompt.traceability.projection_version,
                    scope=prompt.traceability.scope,
                    freshness=prompt.traceability.freshness,
                    grounding_digest=prompt.traceability.grounding_digest,
                    protocol_version="story-context-agent-protocol/v1",
                ),
                synthesis=None,
                analysis_result=None if follow_up else output,
                follow_up_result=output if follow_up else None,
                interaction_traces=traces.traces,
                evaluation_accounting=(
                    traces.evaluation_accounting()
                    if hasattr(traces, "evaluation_accounting") else None
                ),
            ),
        )

    async def _process_investigation(
        self, submission: AiTaskSubmissionRequest, external_job_id: UUID
    ) -> None:
        traces = InteractionTraceCollector(self._provider, submission)
        results: list[dict[str, object]] = []
        protocol_events: list[dict[str, object]] = []
        actions_taken = 0
        rejected_locators: set[tuple[object, ...]] = set()
        budget = submission.metadata["investigation"].get("budget", {})
        maximum_steps = budget.get("maximumSteps", 0)
        is_v3 = self._investigation_protocol_version(submission) == INVESTIGATION_PROTOCOL_V3
        timing = InvestigationTiming(
            submission.metadata["investigation"],
            self._generation_limit,
            getattr(self._callback_client, "action_limit_seconds", None),
            getattr(self._callback_client, "result_limit_seconds", None),
            evaluation_end=getattr(getattr(traces, "evaluation_budget", None), "deadline_monotonic", None),
        ) if is_v3 else None
        prompt: Prompt | None = None
        try:
            if timing is not None:
                require_time(timing.task_deadline())
            prompt = self._prompt_builder.build_investigation(submission)
            decision, prompt = await self._investigation_decision_with_retry(
                submission, prompt, traces, final_required=False, timing=timing
            )
            if (
                is_v3 and isinstance(decision, InvestigationPlanDecision)
                or not is_v3 and not isinstance(decision, InvestigationPlanDecision)
            ):
                raise ValueError(
                    "Initial investigation decision does not match the Core-selected protocol version"
                )
            if isinstance(decision, InvestigationPlanDecision):
                self._append_protocol_event(protocol_events, "PLAN")
                pending = list(decision.plan.actions)
            else:
                if isinstance(decision, InvestigationActionDecision):
                    self._append_protocol_event(
                        protocol_events, "ACTION_PROPOSED",
                        action_id=decision.action.action_id, capability=decision.action.kind,
                    )
                pending = []
            if isinstance(decision, InvestigationPlanDecision) and not pending:
                raise ValueError("Investigation plan must contain an action")
            while True:
                if isinstance(decision, InvestigationFinalDecision):
                    await self._complete_investigation(
                        submission, external_job_id, prompt, traces, decision.stop_reason,
                        decision.result, results, protocol_events, timing=timing,
                    )
                    return
                if actions_taken >= maximum_steps:
                    raise _InvestigationTerminal("BUDGET_EXHAUSTED")
                if (not self._budget_allows_action(budget, results)
                        or timing is not None and (
                            not timing.can_preserve_final(timing.action_limit)
                            or not self._output_reserve_available(prompt, budget, traces)
                        )):
                    # Story 0244: no action can fit the remaining budget; finish
                    # with the gathered evidence instead of sending a doomed action.
                    if timing is not None:
                        self._append_protocol_event(
                            protocol_events, "ACTION_SKIPPED",
                            action_id=decision.action.action_id, capability=decision.action.kind,
                            stop_reason="BUDGET_EXHAUSTED",
                        )
                    decision, prompt = await self._finalize_with_gathered_evidence(
                        submission, results, traces, timing=timing
                    )
                    continue
                if isinstance(decision, InvestigationPlanDecision):
                    if not pending:
                        raise ValueError("Investigation plan did not contain a usable action")
                    action = pending.pop(0)
                elif isinstance(decision, InvestigationActionDecision):
                    action = decision.action
                locator = self._investigation_action_locator(action)
                if locator in rejected_locators:
                    raise _InvestigationTerminal("INVESTIGATION_ACTION_REJECTED")

                evaluation_budget = getattr(traces, "evaluation_budget", None)
                action_accounting = self._action_payload(action, submission, traces)
                self._clamp_action_limits(action_accounting, budget, results)
                action_deadline = timing.action_deadline() if timing is not None else None
                action_started = time.monotonic()
                try:
                    async with logical_operation(action_deadline):
                        if evaluation_budget is not None:
                            evaluation_budget.reserve_operation()
                        self._append_protocol_event(
                            protocol_events, "ACTION_DISPATCHED",
                            action_id=action.action_id, capability=action.kind,
                        )
                        if evaluation_budget is None:
                            response = await self._callback_client.execute_investigation_action(
                                submission.ai_task_id, submission.correlation_id,
                                action_accounting
                            )
                        else:
                            async with asyncio.timeout(evaluation_budget.remaining_seconds()):
                                response = await self._callback_client.execute_investigation_action(
                                    submission.ai_task_id, submission.correlation_id,
                                    action_accounting
                                )
                finally:
                    elapsed = max(0, int((time.monotonic() - action_started) * 1000))
                    previous = getattr(traces, "core_action_round_trip_elapsed_millis", 0)
                    if isinstance(previous, int) and not isinstance(previous, bool) and previous >= 0:
                        traces.core_action_round_trip_elapsed_millis = previous + elapsed
                action_result = response.get("result")
                if not isinstance(action_result, dict):
                    raise _InvestigationTerminal("INVESTIGATION_RESULT_INVALID")
                try:
                    typed_result = InvestigationCapabilityResult.model_validate(action_result)
                except ValidationError as error:
                    raise _InvestigationTerminal("INVESTIGATION_RESULT_INVALID") from error
                self._validate_investigation_identity(submission, typed_result)
                account_generations = getattr(traces, "account_provider_generations", None)
                if account_generations is not None:
                    account_generations(action_accounting["providerGenerationCount"])
                # Keep the complete Core result, including evidence and grounding,
                # in the next prompt. Metadata-only action summaries are not enough.
                result_projection = typed_result.model_dump(
                    mode="json", by_alias=True, exclude_none=True
                )
                result_projection["evidence"] = self._deduplicate_investigation_evidence(
                    results, result_projection.get("evidence", [])
                )
                results.append(result_projection)
                actions_taken += 1
                outcome = typed_result.outcome
                if outcome == "REJECTED":
                    self._append_protocol_event(
                        protocol_events, "ACTION_REJECTED",
                        action_id=action.action_id, capability=action.kind,
                        rejection_code=typed_result.rejection_code,
                    )
                    rejected_locators.add(locator)
                    if self._recoverable_investigation_rejection(typed_result.rejection_code):
                        result = results[-1]
                        result["recoveryFeedback"] = self._recovery_feedback(action)
                        # A precomputed plan may contain additional actions based on
                        # assumptions invalidated by this refusal. Replan from the
                        # bounded Core feedback instead of dispatching that stale tail.
                        pending.clear()
                        if actions_taken < maximum_steps and self._budget_allows_action(budget, results):
                            prompt = self._prompt_builder.build_investigation(submission, results)
                            decision, prompt = await self._investigation_decision_with_retry(
                                submission, prompt, traces, final_required=False, timing=timing
                            )
                            if is_v3 and isinstance(decision, InvestigationActionDecision):
                                self._append_protocol_event(
                                    protocol_events, "ACTION_PROPOSED",
                                    action_id=decision.action.action_id, capability=decision.action.kind,
                                )
                            continue
                        # The final decision is still allowed after the last bounded
                        # attempt; a new action is not.
                        prompt = self._prompt_builder.build_investigation(
                            submission, results, final_required=True
                        )
                        decision, prompt = await self._investigation_decision_with_retry(
                            submission, prompt, traces, final_required=True, timing=timing
                        )
                        continue
                    if typed_result.rejection_code == "BUDGET_EXHAUSTED" and self._has_gathered_evidence(results):
                        decision, prompt = await self._finalize_with_gathered_evidence(
                            submission, results, traces, timing=timing
                        )
                        continue
                    raise _InvestigationTerminal(
                        "BUDGET_EXHAUSTED" if typed_result.rejection_code == "BUDGET_EXHAUSTED"
                        or typed_result.stop_reason == "BUDGET_EXHAUSTED"
                        else "INVESTIGATION_ACTION_REJECTED"
                    )
                if outcome == "UNAVAILABLE":
                    raise _InvestigationTerminal("INVESTIGATION_ACTION_REJECTED")
                self._synchronize_investigation_grounding(submission, response)
                final_required = actions_taken >= maximum_steps
                prompt = self._prompt_builder.build_investigation(
                    submission, results, final_required=final_required
                )
                decision, prompt = await self._investigation_decision_with_retry(
                    submission, prompt, traces, final_required=final_required, timing=timing
                )
                if isinstance(decision, InvestigationPlanDecision):
                    self._append_protocol_event(protocol_events, "PLAN")
                elif is_v3 and isinstance(decision, InvestigationActionDecision):
                    self._append_protocol_event(
                        protocol_events, "ACTION_PROPOSED",
                        action_id=decision.action.action_id,
                        capability=decision.action.kind,
                    )
        except _InvestigationTerminal as error:
            self._append_protocol_event(
                protocol_events, "TERMINAL", stop_reason=self._investigation_stop_reason(error.code)
            )
            await self._send_failure(
                submission, external_job_id, error.code, error, prompt, traces,
                self._investigation_stop_reason(error.code), protocol_events,
                timing=timing,
            )
        except Exception as error:
            stop_reason = self._investigation_stop_reason(self._callback_error_code(error, "INVESTIGATION_FAILED"))
            self._append_protocol_event(protocol_events, "TERMINAL", stop_reason=stop_reason)
            await self._send_failure(
                submission, external_job_id, self._callback_error_code(error, "INVESTIGATION_FAILED"),
                error, prompt, traces,
                stop_reason, protocol_events,
                timing=timing,
            )

    async def _investigation_decision(
        self, submission: AiTaskSubmissionRequest, prompt: Prompt,
        traces: InteractionTraceCollector, *, final_required: bool = False,
        timing: InvestigationTiming | None = None, corrective: bool = False,
    ):
        if timing is not None and not final_required and (
            not timing.can_preserve_final(timing.generation_limit) or timing.action_limit is None
        ):
            final_required = True
            prompt = self._final_only_prompt(prompt)
        try:
            prompt = self._prompt_with_remaining_investigation_budget(
                submission, prompt, traces, final_required=final_required
            )
        except _InvestigationTerminal as budget_stop:
            if (
                final_required
                or self._investigation_protocol_version(submission) != INVESTIGATION_PROTOCOL_V3
                or budget_stop.code != "BUDGET_EXHAUSTED"
                or "FINAL reserve" not in str(budget_stop)
            ):
                raise
            # If another non-final turn cannot preserve the already-authorized
            # FINAL/correction capacity, use that capacity only for FINAL now.
            final_required = True
            prompt = self._prompt_with_remaining_investigation_budget(
                submission, self._final_only_prompt(prompt), traces, final_required=True
            )
        if timing is not None:
            deadline = timing.generation_deadline(final_required=final_required, corrective=corrective)
            require_time(deadline)
            prompt = replace(prompt, logical_deadline=deadline)
        response = await traces.generate_and_validate(
            prompt,
            InvestigationDecisionResponse,
            lambda value: self._validate_investigation_decision(
                submission, value, final_required=final_required
            ),
        )
        return response.root, prompt

    @staticmethod
    def _final_only_prompt(prompt: Prompt) -> Prompt:
        return replace(prompt, user_message=(
            prompt.user_message + "\nReturn FINAL using only the currently authorized evidence. "
            "No further action is allowed; do not return ACTION or PLAN."
        ))

    def _prompt_with_remaining_investigation_budget(
        self,
        submission: AiTaskSubmissionRequest,
        prompt: Prompt,
        traces: InteractionTraceCollector,
        *,
        final_required: bool,
    ) -> Prompt:
        """Clamp every investigation turn to measured Core-authorized capacity."""
        investigation = submission.metadata.get("investigation")
        budget = investigation.get("budget") if isinstance(investigation, dict) else None
        maximum = budget.get("maximumProviderOutputTokens") if isinstance(budget, dict) else None
        if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 1:
            raise _InvestigationTerminal(
                "BUDGET_EXHAUSTED", "Investigation provider output budget is unavailable"
            )

        generations = getattr(traces, "traces", [])
        if any(
            isinstance(getattr(trace, "output_tokens", None), bool)
            or not isinstance(getattr(trace, "output_tokens", None), int)
            or trace.output_tokens < 0
            for trace in generations
        ):
            raise _InvestigationTerminal(
                "BUDGET_EXHAUSTED",
                "A previous provider generation has unknown output usage; no further generation is safe",
            )
        used = sum(
            trace.output_tokens for trace in generations
            if isinstance(getattr(trace, "output_tokens", None), int)
            and not isinstance(trace.output_tokens, bool)
            and trace.output_tokens >= 0
        )
        remaining = maximum - used
        authorized = prompt.generation_parameters.get("maxOutputTokens")
        if (isinstance(authorized, bool) or not isinstance(authorized, int)
                or not 256 <= authorized <= 32_768):
            raise _InvestigationTerminal(
                "BUDGET_EXHAUSTED", "Core did not authorize a usable provider output allowance"
            )
        protocol_v3 = StoryContextAnalysisGenerationService._investigation_protocol_version(submission) == INVESTIGATION_PROTOCOL_V3
        effective_call_allowance = self._effective_investigation_allowance(authorized)
        final_reserve = (
            min(maximum, effective_call_allowance * 2)
            if protocol_v3 and not final_required else 0
        )
        usable = remaining - final_reserve
        if usable < 256:
            reason = (
                "Remaining investigation output budget cannot preserve the FINAL reserve and authorized 256-token minimum"
                if protocol_v3 else
                "Remaining investigation output budget is below the authorized 256-token minimum"
            )
            raise _InvestigationTerminal("BUDGET_EXHAUSTED", reason)
        allowance = min(
            effective_call_allowance,
            usable if protocol_v3 and not final_required else remaining,
        )
        # The agent gets the exact remaining capacity on every turn. This
        # encourages FINAL as soon as evidence suffices without reserving an
        # arbitrary amount of tokens for a later phase.
        marker = "\n\nINVESTIGATION GENERATION BUDGET\n"
        user_message = prompt.user_message.split(marker, 1)[0]
        notice = (
            f"{marker}Core-authorized task maximum: {maximum} output tokens.\n"
            + (
                f"Measured output already consumed: {used}; remaining: {remaining}; "
                f"reserved for FINAL and its permitted correction: {final_reserve}.\n"
                if protocol_v3 else
                f"Measured output already consumed: {used}; remaining: {remaining}.\n"
            )
            + f"This generation is capped at {allowance}. Every generation, including "
            + "invalid output and corrective retries, consumes this same cumulative budget. "
            + "If the supplied evidence is sufficient, return FINAL now; do not spend budget "
            + "on another action. Do not omit evidence or weaken grounding to fit the budget."
            + ("\nNo further action is permitted; return FINAL now." if final_required else "")
        )
        parameters = dict(prompt.generation_parameters)
        parameters["investigationRemainingOutputTokens"] = allowance
        content = f"{prompt.system_message}\n\n{user_message}{notice}"
        digest = hashlib.sha256(content.encode()).hexdigest()
        return replace(
            prompt,
            prompt_id=str(uuid5(NAMESPACE_URL, digest)),
            user_message=f"{user_message}{notice}",
            content_digest=digest,
            generation_parameters=parameters,
        )

    def _effective_investigation_allowance(self, authorized: int) -> int:
        provider = getattr(self, "_provider", None)
        provider_limit = (getattr(provider, "story_context_output_ceiling", None)
                          or getattr(provider, "_max_output_tokens", None))
        if isinstance(provider_limit, int) and not isinstance(provider_limit, bool) and provider_limit > 0:
            return min(authorized, provider_limit)
        return authorized

    def _output_reserve_available(self, prompt, budget, traces) -> bool:
        maximum = budget["maximumProviderOutputTokens"]
        allowance = self._effective_investigation_allowance(prompt.generation_parameters["maxOutputTokens"])
        outputs = [trace.output_tokens for trace in traces.traces]
        if any(value is None for value in outputs):
            return False
        return maximum - sum(outputs) >= min(maximum, 2 * allowance)

    async def _investigation_decision_with_retry(
        self, submission: AiTaskSubmissionRequest, prompt: Prompt,
        traces: InteractionTraceCollector, *, final_required: bool,
        timing: InvestigationTiming | None = None,
    ) -> tuple[object, Prompt]:
        if timing is not None and not final_required and (
            not timing.can_preserve_final(timing.generation_limit) or timing.action_limit is None
        ):
            final_required = True
            prompt = self._final_only_prompt(prompt)
        try:
            decision, effective_prompt = await self._investigation_decision(
                submission, prompt, traces, final_required=final_required, timing=timing
            )
            return decision, effective_prompt
        except _InvestigationTerminal:
            # Budget exhaustion is an execution boundary, not a model-output
            # validation failure; never spend a corrective call after it.
            raise
        except (ValidationError, StoryContextAnalysisOutputValidationError, ValueError) as error:
            if not getattr(error, "retryable", True):
                raise
            corrective_prompt = self._prompt_builder.investigation_corrective_retry(prompt, error)
            traces.retry(error)
            decision, effective_prompt = await self._investigation_decision(
                submission, corrective_prompt, traces, final_required=final_required,
                timing=timing, corrective=True,
            )
            return decision, effective_prompt

    def _validate_investigation_decision(
        self, submission: AiTaskSubmissionRequest, response: InvestigationDecisionResponse,
        *, final_required: bool = False,
    ) -> None:
        decision = response.root
        if final_required and not isinstance(decision, InvestigationFinalDecision):
            raise _InvestigationTerminal("BUDGET_EXHAUSTED")
        if isinstance(decision, InvestigationPlanDecision):
            if self._investigation_protocol_version(submission) == INVESTIGATION_PROTOCOL_V3:
                raise _InvestigationTerminal("INVESTIGATION_IDENTITY_MISMATCH")
            if decision.plan.protocol_version != self._investigation_protocol_version(submission):
                raise _InvestigationTerminal("INVESTIGATION_IDENTITY_MISMATCH")
        if isinstance(decision, InvestigationFinalDecision):
            # Story 0245: aliases resolve to exact references before validation.
            self._resolved(decision.result, submission.grounding_contract or {})
            self._synchronize_output_classification(decision.result)
            self._validate_output(
                provider_result_to_internal(decision.result),
                submission.selected_knowledge,
                submission.grounding_contract or {},
            )

    async def _complete_investigation(
        self, submission: AiTaskSubmissionRequest, external_job_id: UUID,
        prompt: Prompt | None, traces: InteractionTraceCollector,
        stop_reason,
        provider_result: ProviderStoryContextAnalysisResult,
        results: list[dict[str, object]],
        protocol_events: list[dict[str, object]],
        *,
        timing: InvestigationTiming | None = None,
    ) -> None:
        if prompt is None:
            raise ValueError("Investigation final prompt is missing")
        if (submission.metadata.get("investigation", {}).get("requiredEvidence") is True
                and not self._has_usable_investigation_evidence(submission, results)):
            result_count = sum(1 for result in results if result.get("outcome") == "RESULTS")
            evidence_count = sum(
                len(result.get("evidence", []))
                for result in results
                if result.get("outcome") == "RESULTS" and isinstance(result.get("evidence"), list)
            )
            citable_count = sum(
                1
                for result in results
                if result.get("outcome") == "RESULTS"
                for evidence in result.get("evidence", [])
                if isinstance(evidence, dict) and evidence.get("citable") is True
            )
            raise _InvestigationTerminal(
                "INVESTIGATION_INCOMPLETE_NO_EVIDENCE",
                "Required citable evidence was not returned "
                f"(resultActions={result_count}, evidenceItems={evidence_count}, "
                f"citableItems={citable_count})",
            )
        output = provider_result_to_internal(provider_result)
        self._synchronize_output_classification(output)
        output = self._apply_execution_provenance(output, prompt)
        self._validate_output(output, submission.selected_knowledge, submission.grounding_contract or {})
        if timing is not None:
            require_time(timing.work_end())
        self._append_protocol_event(protocol_events, "FINAL", stop_reason=stop_reason.value)
        await self._send_result(
            submission,
            AiTaskResultRequest(
                correlation_id=submission.correlation_id,
                external_job_id=str(external_job_id), status=AiTaskResultStatus.COMPLETED,
                completed_at=datetime.now(timezone.utc), proposals=[], error=None,
                prompt_execution=self._execution_metadata(prompt), analysis_result=output,
                investigation_stop_reason=stop_reason,
                investigation_protocol=self._protocol_trace(submission, protocol_events, traces),
                investigation_provider_generation_count=len(traces.traces),
                investigation_provider_elapsed_millis=sum(trace.duration_ms for trace in traces.traces),
                investigation_provider_output_tokens=self._provider_output_tokens(traces),
                interaction_traces=traces.traces,
                evaluation_accounting=(
                    traces.evaluation_accounting()
                    if hasattr(traces, "evaluation_accounting") else None
                ),
            ), timing=timing,
        )

    @staticmethod
    def _resolved(output, grounding_contract):
        """Story 0245: replace citable aliases (R1..Rn) in place; unknown aliases stay and fail validation."""
        resolve_reference_aliases(output, grounding_contract)
        return output

    @staticmethod
    def _synchronize_output_classification(output: StoryContextAnalysisResult) -> None:
        """Fill omitted redundant classifications from the already supplied grounding metadata."""
        findings = [
            ("objectiveUnderstanding", output.objective_understanding),
            *[
                (f"architectureFindings[{index}]", finding)
                for index, finding in enumerate(output.architecture_findings)
            ],
            *[
                (f"decisionFindings[{index}]", finding)
                for index, finding in enumerate(output.decision_findings)
            ],
            *[
                (f"evidenceFindings[{index}]", finding)
                for index, finding in enumerate(output.evidence_findings)
            ],
            *[
                (f"historicalContext[{index}]", finding)
                for index, finding in enumerate(output.historical_context)
            ],
            *[
                (f"constraintFindings[{index}]", finding)
                for index, finding in enumerate(output.constraint_findings)
            ],
            *[
                (f"impactedComponentFindings[{index}]", finding)
                for index, finding in enumerate(output.impacted_component_findings)
            ],
        ]
        entries = list(output.output_classification.entries)
        classified_references = {entry.finding_reference for entry in entries}
        entries.extend(
            [
                ClassificationEntry(
                    findingReference=reference,
                    classification=finding.grounding.classification,
                    grounded=finding.grounding.grounded,
                )
                for reference, finding in findings
                if finding.grounding is not None and reference not in classified_references
            ]
        )
        output.output_classification = OutputClassification(entries=entries)

    async def _finalize_with_gathered_evidence(self, submission, results, traces, *, timing=None):
        if (submission.metadata["investigation"].get("requiredEvidence") is not False
                and not self._has_gathered_evidence(results)):
            raise _InvestigationTerminal("BUDGET_EXHAUSTED")
        prompt = self._prompt_builder.build_investigation(submission, results, final_required=True)
        return await self._investigation_decision_with_retry(
            submission, prompt, traces, final_required=True, timing=timing
        )

    @staticmethod
    def _has_gathered_evidence(results: list[dict[str, object]]) -> bool:
        return any(
            result.get("outcome") == "RESULTS" and result.get("evidence") for result in results
        )

    @staticmethod
    def _recoverable_investigation_rejection(code: str | None) -> bool:
        # These describe a correctable proposal, not an authorization decision.
        # Core's rejection remains final for that specific action.
        return code in {"PATH_OUT_OF_SCOPE", "INVALID_LOCATOR", "CAPABILITY_LIMIT_EXCEEDED"}

    @staticmethod
    def _investigation_action_locator(action: object) -> tuple[object, ...]:
        """Stable target identity used only to prevent repeating a rejected locator."""
        return (
            getattr(action, "kind", None),
            getattr(action, "project_slug", None),
            getattr(action, "revision", None),
            getattr(action, "query", None),
            getattr(action, "path_prefix", None),
            getattr(action, "path", None),
            getattr(action, "start_line", None),
            getattr(action, "end_line", None),
            getattr(action, "result_limit", None),
            getattr(action, "maximum_bytes", None),
            getattr(action, "maximum_tokens", None),
        )

    @staticmethod
    def _recovery_feedback(action: object) -> dict[str, object]:
        """Expose only the rejected locator needed to choose a different safe action."""
        feedback: dict[str, object] = {
            "kind": getattr(action, "kind", None),
            "actionId": getattr(action, "action_id", None),
        }
        for attribute, key in (
            ("path_prefix", "pathPrefix"), ("path", "path"),
            ("start_line", "startLine"), ("end_line", "endLine"),
        ):
            value = getattr(action, attribute, None)
            if value is not None:
                feedback[key] = value
        return feedback

    @staticmethod
    def _consumed(results: list[dict[str, object]]) -> tuple[int, int, int, int]:
        """Mirrors Core's usage accounting for retrieval actions (Story 0244).

        Core counts one retrieval call per executed action, the returned
        evidence items, the UTF-8 bytes of their summary and content, and
        tokens as bytes // 4. Rejected actions consume no retrieval call.
        """
        calls = items = size = tokens = 0
        for result in results:
            if result.get("outcome") in {"REJECTED", "DUPLICATE"}:
                continue
            calls += 1
            evidence = result.get("evidence") or []
            items += len(evidence)
            action_bytes = 0
            for value in evidence:
                if not isinstance(value, dict):
                    continue
                for key in ("summary", "content"):
                    text = value.get(key)
                    if isinstance(text, str):
                        action_bytes += len(text.encode("utf-8"))
            size += action_bytes
            tokens += action_bytes // 4
        return calls, items, size, tokens

    @classmethod
    def _remaining(cls, budget: dict, results: list[dict[str, object]]) -> dict[str, int]:
        calls, items, size, tokens = cls._consumed(results)
        return {
            "retrievalCalls": int(budget.get("maximumRetrievalCalls", 0)) - calls,
            "resultLimit": int(budget.get("maximumEvidenceItems", 0)) - items,
            "maximumBytes": int(budget.get("maximumBytes", 0)) - size,
            "maximumTokens": int(budget.get("maximumTokens", 0)) - tokens,
        }

    @classmethod
    def _budget_allows_action(cls, budget: dict, results: list[dict[str, object]]) -> bool:
        return all(value >= 1 for value in cls._remaining(budget, results).values())

    @classmethod
    def _clamp_action_limits(
        cls, payload: dict[str, object], budget: dict, results: list[dict[str, object]]
    ) -> None:
        """Story 0244: never request more than the remaining investigation budget.

        Only lowers the model's limits; Core still validates every action
        authoritatively against its own usage record.
        """
        limits = payload.get("limits")
        if not isinstance(limits, dict):
            return
        remaining = cls._remaining(budget, results)
        capability_limits = (
            {"resultLimit": 20, "maximumBytes": 64_000, "maximumTokens": 8_000}
            if payload.get("kind") == "SEARCH_EVIDENCE"
            else {"resultLimit": 1, "maximumBytes": 64_000, "maximumTokens": 8_000}
        )
        for key in ("resultLimit", "maximumBytes", "maximumTokens"):
            value = limits.get(key)
            if isinstance(value, int) and remaining[key] >= 1:
                limits[key] = min(value, remaining[key], capability_limits[key])

    @staticmethod
    def _action_payload(action: object, submission, traces) -> dict[str, object]:
        accounting_delta = getattr(traces, "provider_accounting_delta", None)
        if accounting_delta is None:
            generation_count, elapsed_millis, output_tokens = 1, 0, getattr(
                traces, "last_provider_output_tokens", 0
            )

        else:
            generation_count, elapsed_millis, output_tokens = accounting_delta()
        payload = action.model_dump(mode="json", by_alias=True, exclude_none=True)
        investigation = submission.metadata.get("investigation")
        if not isinstance(investigation, dict):
            raise _InvestigationTerminal("INVESTIGATION_STATE_INVALID")
        payload.update({
            "protocolVersion": StoryContextAnalysisGenerationService._investigation_protocol_version(submission),
            "executionId": investigation.get("executionId"),
            "parentTaskId": str(submission.ai_task_id),
            "correlationId": str(submission.correlation_id),
            "provider": submission.provider,
            "credentialBindingId": str(submission.credential_binding_id),
            "providerGenerationCount": generation_count,
            "providerElapsedMillis": elapsed_millis,
            "providerOutputTokens": output_tokens,
        })
        kind = payload.pop("kind")
        payload["limits"] = {
            "resultLimit": payload.pop("resultLimit"),
            "maximumBytes": payload.pop("maximumBytes"),
            "maximumTokens": payload.pop("maximumTokens"),
        }
        if kind == "SEARCH_EVIDENCE":
            payload["kind"] = kind
            if "pathPrefix" in payload:
                payload["path"] = payload.pop("pathPrefix")
        else:
            payload["kind"] = kind
            payload["range"] = {
                "startLine": payload.pop("startLine"),
                "endLine": payload.pop("endLine"),
            }
        return payload

    @staticmethod
    def _has_usable_investigation_evidence(
        submission: AiTaskSubmissionRequest, results: list[dict[str, object]]
    ) -> bool:
        investigation = submission.metadata.get("investigation")
        if not isinstance(investigation, dict) or investigation.get("requiredEvidence") is not True:
            return True
        scope = investigation.get("scope") if isinstance(investigation, dict) else None
        revision = scope.get("revision") if isinstance(scope, dict) else None
        if not isinstance(revision, str) or not revision:
            return False
        for result in results:
            if not isinstance(result, dict) or result.get("outcome") != "RESULTS":
                continue
            evidence_items = result.get("evidence")
            if not isinstance(evidence_items, list):
                continue
            for evidence in evidence_items:
                if not isinstance(evidence, dict):
                    continue
                evidence_revision = evidence.get("revision")
                if (isinstance(evidence_revision, str)
                        and evidence_revision
                        and evidence.get("citable") is True
                        and evidence_revision == revision
                        and isinstance(evidence.get("reference"), str)
                        and evidence["reference"].strip()):
                    return True
        return False

    @staticmethod
    def _deduplicate_investigation_evidence(
        prior_results: list[dict[str, object]], current: object
    ) -> list[dict[str, object]]:
        """Drop only identical Core evidence identities; reject locator/content drift."""
        seen: dict[tuple[object, ...], str] = {}
        for result in prior_results:
            evidence_items = result.get("evidence")
            if not isinstance(evidence_items, list):
                continue
            for evidence in evidence_items:
                if not isinstance(evidence, dict) or not isinstance(evidence.get("reference"), str):
                    continue
                identity = StoryContextAnalysisGenerationService._investigation_evidence_identity(evidence)
                content = evidence.get("content")
                if content is None:
                    content = evidence.get("summary")
                seen[identity] = hashlib.sha256(
                    str(content or "").encode()
                ).hexdigest()

        if not isinstance(current, list):
            return []
        unique: list[dict[str, object]] = []
        for evidence in current:
            if not isinstance(evidence, dict) or not isinstance(evidence.get("reference"), str):
                continue
            identity = StoryContextAnalysisGenerationService._investigation_evidence_identity(evidence)
            content = evidence.get("content")
            if content is None:
                content = evidence.get("summary")
            content_digest = hashlib.sha256(str(content or "").encode()).hexdigest()
            previous_digest = seen.get(identity)
            if previous_digest is not None:
                if previous_digest != content_digest:
                    raise _InvestigationTerminal(
                        "INVESTIGATION_RESULT_INVALID",
                        "Core returned different content for an identical pinned evidence locator",
                    )
                continue
            seen[identity] = content_digest
            unique.append(evidence)
        return unique

    @staticmethod
    def _investigation_evidence_identity(evidence: dict[str, object]) -> tuple[object, ...]:
        return (
            evidence.get("reference"),
            evidence.get("sourceType"),
            evidence.get("revision"),
            evidence.get("path"),
            evidence.get("startLine"),
            evidence.get("endLine"),
            evidence.get("identifier"),
        )

    @staticmethod
    def _validate_investigation_identity(submission, result: InvestigationCapabilityResult) -> None:
        investigation = submission.metadata.get("investigation")
        if not isinstance(investigation, dict) or result.protocol_version != StoryContextAnalysisGenerationService._investigation_protocol_version(submission) \
                or str(result.parent_task_id) != str(submission.ai_task_id) \
                or str(result.execution_id) != str(investigation.get("executionId")):
            raise _InvestigationTerminal("INVESTIGATION_IDENTITY_MISMATCH")

    @staticmethod
    def _investigation_enabled(submission: AiTaskSubmissionRequest) -> bool:
        value = submission.metadata.get("investigation")
        return (
            isinstance(value, dict)
            and value.get("initialized") is True
            and value.get("protocolVersion") in {
                INVESTIGATION_PROTOCOL_VERSION, INVESTIGATION_PROTOCOL_V3
            }
        )

    @staticmethod
    def _investigation_protocol_version(submission: AiTaskSubmissionRequest) -> str:
        value = submission.metadata.get("investigation")
        version = value.get("protocolVersion") if isinstance(value, dict) else None
        if version is None:
            return INVESTIGATION_PROTOCOL_VERSION
        if version not in {INVESTIGATION_PROTOCOL_VERSION, INVESTIGATION_PROTOCOL_V3}:
            raise _InvestigationTerminal("INVESTIGATION_STATE_INVALID")
        return version

    @staticmethod
    def _synchronize_investigation_grounding(
        submission: AiTaskSubmissionRequest, response: dict[str, object]
    ) -> None:
        result = response.get("result")
        if not isinstance(result, dict):
            raise _InvestigationTerminal("INVESTIGATION_RESULT_INVALID")
        contract = result.get("groundingContract")
        digest = result.get("groundingDigest")
        if not isinstance(contract, dict) or not isinstance(
            contract.get("allowedGroundingReferences"), list
        ) or not isinstance(digest, str) or len(digest) != 64:
            raise _InvestigationTerminal("GROUNDING_CONTRACT_INVALID")
        expected = hashlib.sha256(
            json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
        if digest != expected:
            raise _InvestigationTerminal("GROUNDING_CONTRACT_INVALID")
        # The action response carries an expanded, task-authorized contract for
        # validating citations in subsequent prompts. Its digest is not the
        # identity of the immutable submission snapshot used by the final
        # callback, so keep metadata["groundingDigest"] bound to the initial
        # Core-issued contract.
        submission.grounding_contract = contract

    def _apply_execution_provenance(
        self, output: StoryContextAnalysisResult, prompt: Prompt
    ) -> StoryContextAnalysisResult:
        payload = output.model_dump(mode="json", by_alias=True)
        payload["confidence"] = {
            "level": output.confidence.level,
            "rationale": output.confidence.rationale,
        }
        provenance = payload["provenance"]
        provenance.update({
            "contextDigest": prompt.traceability.context_digest,
            "promptVersion": prompt.prompt_version,
            "provider": self._provider.provider_name,
            "modelIdentifier": self._provider.model_identifier,
            "promptContentDigest": prompt.content_digest,
            "intentId": prompt.intent_id,
            "intentVersion": prompt.intent_version,
        })
        return StoryContextAnalysisResult.model_validate(payload)

    async def _generate_and_validate(
        self,
        prompt: Prompt,
        context: dict[str, object],
        grounding_contract: dict[str, object],
        traces: InteractionTraceCollector,
    ) -> StoryContextAnalysisResult | StoryAgentFollowUpResult:
        if self._is_follow_up_from_prompt(prompt):
            provider_output = await traces.generate_and_validate(
                prompt,
                StoryAgentFollowUpResult,
                lambda output: self._validate_follow_up_output(output, grounding_contract),
            )
            return provider_output
        provider_output = await traces.generate_and_validate(
            prompt,
            ProviderStoryContextAnalysisResult,
            lambda output: self._validate_output(
                provider_result_to_internal(
                    self._resolved(output, grounding_contract)
                ), context, grounding_contract
            ),
        )
        return provider_result_to_internal(provider_output)

    def _is_follow_up(self, submission: AiTaskSubmissionRequest) -> bool:
        return isinstance(submission.metadata.get("parentSnapshotId"), str)

    def _is_follow_up_from_prompt(self, prompt: Prompt) -> bool:
        return "FOLLOW-UP QUESTION" in getattr(prompt, "user_message", "")

    def _validate_follow_up_output(
        self, output: StoryAgentFollowUpResult, grounding_contract: dict[str, object]
    ) -> None:
        allowed_refs = self._allowed_grounding_refs(grounding_contract)
        references = output.evidence_references + output.next_step.evidence_references
        for uncertainty in output.uncertainties:
            references.extend(getattr(uncertainty, "related_evidence", []))
        unknown = {reference.reference for reference in references} - allowed_refs
        if unknown:
            raise StoryContextAnalysisUnknownReferenceError(
                f"Follow-up references unknown evidence: {sorted(unknown)}"
            )
    def _allowed_grounding_refs(self, grounding_contract: dict[str, object]) -> set[str]:
        typed_list = grounding_contract.get("allowedGroundingReferences")
        if grounding_contract.get("groundingContractVersion") != "story-context-grounding/v1" or not isinstance(typed_list, list):
            raise StoryContextAnalysisContractGroundingError("typed grounding allow-list is required")
        allowed_refs: set[str] = set()
        for entry in typed_list:
            if not isinstance(entry, dict) or entry.get("type") != "REPOSITORY_EVIDENCE":
                raise StoryContextAnalysisContractGroundingError("Invalid typed repository grounding reference")
            if entry.get("scope") != "PROJECT_REVISION" or not entry.get("project") or not entry.get("revision"):
                raise StoryContextAnalysisContractGroundingError("Repository grounding scope is incomplete")
            reference = entry.get("ref")
            if not isinstance(reference, str) or not reference:
                raise StoryContextAnalysisMappingGroundingError("Repository grounding reference is missing")
            if reference != entry.get("coreReference") or reference != entry.get("taskReference"):
                raise StoryContextAnalysisMappingGroundingError("Repository grounding mapping is inconsistent")
            allowed_refs.add(reference)
        return allowed_refs

    def _validate_output(
        self,
        output: StoryContextAnalysisResult,
        context: dict[str, object],
        grounding_contract: dict[str, object],
    ) -> None:
        # Use Java-authored grounding contract (authoritative per Story 0112 D14)
        if grounding_contract.get("groundingContractVersion") != "story-context-grounding/v1":
            raise StoryContextAnalysisContractGroundingError("V1 requires the typed grounding contract")
        if "allowedEvidenceReferences" in grounding_contract:
            raise StoryContextAnalysisContractGroundingError("legacy grounding allow-list is forbidden in V1")
        allowed_refs = set()
        typed_list = grounding_contract.get("allowedGroundingReferences")
        if not isinstance(typed_list, list):
            raise StoryContextAnalysisContractGroundingError("typed grounding allow-list is required")
        for entry in typed_list:
            if not isinstance(entry, dict) or entry.get("type") != "REPOSITORY_EVIDENCE":
                raise StoryContextAnalysisContractGroundingError("Invalid typed repository grounding reference")
            scope = entry.get("scope")
            if scope != "PROJECT_REVISION":
                raise StoryContextAnalysisContractGroundingError("REPOSITORY scope is forbidden in Story Context V1")
            if not entry.get("project") or not entry.get("revision"):
                raise StoryContextAnalysisContractGroundingError("Repository grounding scope is incomplete")
            if entry.get("ref") != entry.get("coreReference") or entry.get("ref") != entry.get("taskReference"):
                raise StoryContextAnalysisMappingGroundingError("Repository grounding mapping is inconsistent")
            if isinstance(entry.get("ref"), str):
                allowed_refs.add(entry["ref"])

        resource_by_reference = {
            entry["ref"]: entry["resource"]
            for entry in typed_list
            if isinstance(entry, dict)
            and isinstance(entry.get("ref"), str)
            and isinstance(entry.get("resource"), str)
        }
        preparation = output.implementation_preparation
        preparation_items = (
            preparation.affected_files + preparation.constraints + preparation.test_plan
        )
        for item in preparation_items:
            if not item.evidence_references:
                raise StoryContextAnalysisMissingEvidenceError(
                    "Implementation preparation item is ungrounded"
                )
            unknown = {
                reference.reference for reference in item.evidence_references
            } - allowed_refs
            if unknown:
                raise StoryContextAnalysisUnknownReferenceError(
                    f"Implementation preparation references unknown evidence: {sorted(unknown)}"
                )
        for item in preparation.affected_files:
            supported = any(
                item.path == reference.reference
                or item.path == reference.resource
                or (reference.resource is not None and reference.resource.endswith(f"/{item.path}"))
                or item.path == resource_by_reference.get(reference.reference)
                or (
                    resource_by_reference.get(reference.reference) is not None
                    and resource_by_reference[reference.reference].endswith(f"/{item.path}")
                )
                for reference in item.evidence_references
            )
            if not supported:
                raise StoryContextAnalysisGroundingError(
                    f"Affected file is not supported by cited evidence: {item.path}"
                )

        self._validate_requested_file_grounding(output, context, typed_list)

        all_findings = (
            output.architecture_findings
            + output.decision_findings
            + output.evidence_findings
            + output.historical_context
            + output.constraint_findings
            + output.impacted_component_findings
        )

        causal_claims = getattr(output, "causal_claims", [])
        causal_assessment = getattr(output, "causal_assessment", None)
        causal_required = (grounding_contract.get("causalAnswerRequired") is True
                           or grounding_contract.get("causalContractVersion") == "V2")
        if (not all_findings
                and not output.objective_understanding.summary.strip()
                and output.objective_understanding.grounding is None
                and not causal_claims
                and causal_assessment is None
                and not causal_required):
            raise StoryContextAnalysisOutputValidationError(
                "Result is fully empty: no findings, no objective understanding summary, "
                "no grounding metadata, and no causal content. "
                "The context was too constrained to produce a substantive response."
            )

        objective_grounding = output.objective_understanding.grounding
        if output.objective_understanding.summary.strip() and objective_grounding is None:
            raise StoryContextAnalysisMissingEvidenceError(
                "objectiveUnderstanding.summary requires grounding metadata"
            )
        if objective_grounding is not None:
            objective_refs = {er.reference for er in objective_grounding.evidence_references}
            unknown_objective = objective_refs - allowed_refs
            if unknown_objective:
                raise StoryContextAnalysisUnknownReferenceError(
                    f"Objective understanding references unknown evidence: {sorted(unknown_objective)}"
                )
            self._validate_claim_support(
                objective_grounding,
                allowed_refs,
                "objectiveUnderstanding",
            )
            if objective_grounding.classification in {"FACTUAL_EXTRACTION", "AI_INTERPRETATION"}:
                if not objective_grounding.grounded or not objective_refs:
                    raise StoryContextAnalysisMissingEvidenceError(
                        "Grounded objective understanding requires evidence references"
                    )
            elif objective_grounding.grounded and not objective_refs:
                raise StoryContextAnalysisMissingEvidenceError(
                    "Grounded objective understanding requires evidence references"
                )

        causal_assessment = getattr(output, "causal_assessment", None)
        if grounding_contract.get("causalContractVersion") == "V2":
            self._validate_v2_assessment(causal_assessment, output, allowed_refs, grounding_contract)
        causal_claims = output.causal_claims
        if grounding_contract.get("causalContractVersion") != "V2" \
                and grounding_contract.get("causalAnswerRequired") is True and not causal_claims:
            raise StoryContextAnalysisOutputValidationError(
                "causal answer is required; causalClaims must contain an explicit claim"
            )
        required_relationship = grounding_contract.get("causalRelationship")
        if grounding_contract.get("causalContractVersion") != "V2" \
                and grounding_contract.get("causalAnswerRequired") is True and isinstance(required_relationship, dict):
            source = required_relationship.get("source")
            target = required_relationship.get("target")
            if isinstance(source, str) and isinstance(target, str):
                if len(causal_claims) != 1 or (causal_claims[0].source, causal_claims[0].target) != (source, target):
                    raise StoryContextAnalysisOutputValidationError(
                        f"causal answer must contain exactly the required relationship: {source} -> {target}"
                    )
        seen_pairs: set[tuple[str, str]] = set()
        for claim in causal_claims:
            pair = (claim.source, claim.target)
            if pair in seen_pairs:
                raise StoryContextAnalysisOutputValidationError(
                    f"Duplicate causal relationship: {claim.source} -> {claim.target}"
                )
            seen_pairs.add(pair)
            if claim.source == claim.target:
                raise StoryContextAnalysisOutputValidationError(
                    f"Causal claim source and target must differ: {claim.source}"
                )
            if claim.causal_classification in {
                CausalClassification.EXPLICITLY_DOCUMENTED,
                CausalClassification.STRONGLY_SUPPORTED,
            } and not claim.evidence_references:
                raise StoryContextAnalysisCausalSupportError(
                    f"Affirmative causal claim {claim.source} -> {claim.target} requires evidence"
                )
            if claim.causal_classification.value == "NOT_ESTABLISHED" and claim.evidence_basis in {
                CausalEvidenceBasis.DIRECT_DOCUMENTATION,
                CausalEvidenceBasis.MATERIAL_CORROBORATION,
            }:
                raise StoryContextAnalysisSemanticSupportError(
                    f"NOT_ESTABLISHED causal claim {claim.source} -> {claim.target} has affirmative evidenceBasis"
                )
            claim_refs = {er.reference for er in claim.evidence_references}
            unknown = claim_refs - allowed_refs
            if unknown:
                raise StoryContextAnalysisUnknownReferenceError(
                    f"Causal claim {claim.source} -> {claim.target} references unknown evidence: {sorted(unknown)}"
                )
            if any(er.role is None for er in claim.evidence_references):
                raise StoryContextAnalysisCausalSupportError(
                    f"Causal claim {claim.source} -> {claim.target} requires an evidence role for every reference"
                )
            maximum = maximum_defensible_classification(claim.evidence_references)
            rank = {
                CausalClassification.NOT_ESTABLISHED: 0,
                CausalClassification.STRONGLY_SUPPORTED: 1,
                CausalClassification.EXPLICITLY_DOCUMENTED: 2,
            }
            if rank[claim.causal_classification] > rank[maximum]:
                raise StoryContextAnalysisSemanticSupportError(
                    f"Causal claim {claim.source} -> {claim.target} classification exceeds defensible evidence level: "
                    f"selected={claim.causal_classification.value}, maximum={maximum.value}"
                )
            if claim.causal_classification is CausalClassification.STRONGLY_SUPPORTED:
                material_refs = {
                    er.reference for er in claim.evidence_references
                    if er.role is CausalEvidenceRole.MATERIAL_RELATIONSHIP_SUPPORT
                }
                if len(material_refs) < 2:
                    raise StoryContextAnalysisSemanticSupportError(
                        f"Causal claim {claim.source} -> {claim.target} requires two distinct material supports"
                    )

        for finding in all_findings:
            finding_refs = {er.reference for er in finding.grounding.evidence_references}
            unknown = finding_refs - allowed_refs
            if unknown:
                raise StoryContextAnalysisUnknownReferenceError(
                    f"Finding {self._finding_label(finding)} references unknown evidence: {sorted(unknown)}"
                )
            self._validate_claim_support(
                finding.grounding,
                allowed_refs,
                self._finding_label(finding),
            )
            if finding.grounding.classification not in {"FACTUAL_EXTRACTION", "AI_INTERPRETATION", "RECOMMENDATION"}:
                raise StoryContextAnalysisOutputValidationError(
                    f"Invalid classification: {finding.grounding.classification}"
                )
            if finding.grounding.classification in {"FACTUAL_EXTRACTION", "AI_INTERPRETATION"} and not finding.grounding.grounded:
                raise StoryContextAnalysisOutputValidationError(
                    f"FACTUAL_EXTRACTION and AI_INTERPRETATION findings must be grounded"
                )
            if (
                finding.grounding.classification in {"FACTUAL_EXTRACTION", "AI_INTERPRETATION"}
                and not finding.grounding.evidence_references
            ):
                raise StoryContextAnalysisMissingEvidenceError(
                    f"Finding {self._finding_label(finding)} requires at least one evidence reference"
                )
            # Validate relationType for relationship-bearing findings
            finding_type = type(finding).__name__.lower().replace("finding", "_findings").replace("historicalcontextitem", "historical_context")
            if finding_type in RELATIONSHIP_BEARING_FINDING_TYPES:
                if finding.grounding.relation_type is None:
                    raise StoryContextAnalysisRelationTypeError(
                        f"Finding {self._finding_label(finding)} must have relationType"
                    )
                if finding.grounding.relation_type.value not in VALID_RELATION_TYPES:
                    raise StoryContextAnalysisRelationTypeError(
                        f"Finding {self._finding_label(finding)} has invalid relationType: {finding.grounding.relation_type.value}"
                    )

        valid_classification_references: set[str] = set()
        if output.objective_understanding.grounding is not None:
            valid_classification_references.add("objectiveUnderstanding")
        for field_name, findings in (
            ("architectureFindings", output.architecture_findings),
            ("decisionFindings", output.decision_findings),
            ("evidenceFindings", output.evidence_findings),
            ("historicalContext", output.historical_context),
            ("constraintFindings", output.constraint_findings),
            ("impactedComponentFindings", output.impacted_component_findings),
        ):
            valid_classification_references.update(
                f"{field_name}[{index}]" for index in range(len(findings))
            )
        grounding_by_reference: dict[str, object] = {}
        if output.objective_understanding.grounding is not None:
            grounding_by_reference["objectiveUnderstanding"] = output.objective_understanding.grounding
        for field_name, findings in (
            ("architectureFindings", output.architecture_findings),
            ("decisionFindings", output.decision_findings),
            ("evidenceFindings", output.evidence_findings),
            ("historicalContext", output.historical_context),
            ("constraintFindings", output.constraint_findings),
            ("impactedComponentFindings", output.impacted_component_findings),
        ):
            grounding_by_reference.update(
                {
                    f"{field_name}[{index}]": finding.grounding
                    for index, finding in enumerate(findings)
                }
            )

        classified_references: set[str] = set()
        for entry in output.output_classification.entries:
            if entry.finding_reference not in valid_classification_references:
                raise StoryContextAnalysisOutputValidationError(
                    f"outputClassification references unknown item: {entry.finding_reference}"
                )
            if entry.finding_reference in classified_references:
                raise StoryContextAnalysisOutputValidationError(
                    f"outputClassification contains duplicate item: {entry.finding_reference}"
                )
            classified_references.add(entry.finding_reference)
            grounding = grounding_by_reference.get(entry.finding_reference)
            if grounding is None or (
                entry.classification != grounding.classification
                or entry.grounded != grounding.grounded
            ):
                expected = (
                    f"classification={grounding.classification}, grounded={grounding.grounded}"
                    if grounding is not None
                    else "no matching grounded finding"
                )
                raise StoryContextAnalysisOutputValidationError(
                    f"outputClassification disagrees with grounding: {entry.finding_reference}; "
                    f"received classification={entry.classification}, grounded={entry.grounded}; "
                    f"expected {expected}"
                )
        missing_classifications = set(grounding_by_reference) - classified_references
        if missing_classifications:
            raise StoryContextAnalysisOutputValidationError(
                f"outputClassification omits items: {sorted(missing_classifications)}"
            )

        for unc in output.uncertainties:
            for er in unc.related_evidence:
                if er.reference not in allowed_refs:
                    raise StoryContextAnalysisUnknownReferenceError(
                        f"Uncertainty references unknown evidence: {er.reference}"
                    )

        if output.confidence.level not in {"HIGH", "MEDIUM", "LOW"}:
            raise StoryContextAnalysisOutputValidationError(
                f"Invalid confidence level: {output.confidence.level}"
            )

        for cls in output.output_classification.entries:
            if cls.classification not in {"FACTUAL_EXTRACTION", "AI_INTERPRETATION", "RECOMMENDATION"}:
                raise StoryContextAnalysisOutputValidationError(
                    f"Invalid output classification: {cls.classification}"
                )

    @staticmethod
    def _validate_claim_support(
        grounding: object,
        allowed_refs: set[str],
        owner: str,
    ) -> None:
        for claim_support in grounding.claim_support:
            unknown = {
                reference.reference
                for reference in claim_support.evidence_references
            } - allowed_refs
            if unknown:
                raise StoryContextAnalysisUnknownReferenceError(
                    f"Claim support for {owner} references unknown evidence: {sorted(unknown)}"
                )

    @staticmethod
    def _finding_label(finding: object) -> str:
        # ImpactedComponentFinding has componentName instead of title.
        return str(getattr(finding, "title", None) or getattr(finding, "component_name", None) or "<unnamed>")

    def _validate_requested_file_grounding(
        self,
        output: StoryContextAnalysisResult,
        context: dict[str, object],
        typed_list: list[object],
    ) -> None:
        request = context.get("request") or context.get("scope")
        if not isinstance(request, dict):
            return
        requested_files = request.get("files")
        if not isinstance(requested_files, list) or not requested_files:
            return
        requested = {value for value in requested_files if isinstance(value, str) and value}
        if not requested:
            return

        file_grounded_refs = {
            entry.get("ref")
            for entry in typed_list
            if isinstance(entry, dict)
            and isinstance(entry.get("ref"), str)
            and any(
                entry["ref"] == file or entry["ref"].endswith(f":{file}")
                or (isinstance(entry.get("provenance"), dict)
                    and entry["provenance"].get("originatingFile") == file)
                for file in requested
            )
        }
        if not file_grounded_refs:
            return
        findings = (
            output.architecture_findings
            + output.decision_findings
            + output.evidence_findings
            + output.historical_context
            + output.constraint_findings
            + output.impacted_component_findings
        )
        for finding in findings:
            references = {
                value.reference for value in finding.grounding.evidence_references
            }
            if references and not references & file_grounded_refs:
                raise StoryContextAnalysisRequestedFileScopeError(
                    f"Finding {self._finding_label(finding)} does not cite evidence from requested file scope"
                )

    def _validate_v2_assessment(
        self,
        assessment: CausalAssessment | None,
        output: StoryContextAnalysisResult,
        allowed_refs: set[str],
        grounding_contract: dict[str, object],
    ) -> None:
        if assessment is None:
            if grounding_contract.get("causalAnswerRequired") is True:
                raise StoryContextAnalysisOutputValidationError(
                    "causal answer is required; causalAssessment must be present"
                )
            return
        if getattr(output, "causal_claims", []) and grounding_contract.get("causalAnswerRequired") is True:
            raise StoryContextAnalysisOutputValidationError(
                "V2 causal output must not contain legacy causalClaims"
            )
        question = grounding_contract.get("causalQuestion")
        if not isinstance(question, dict):
            raise StoryContextAnalysisOutputValidationError("V2 causalQuestion is missing")
        expected = (
            question.get("source"), question.get("target"),
            question.get("relationAsked"), bool(question.get("answerRequired")),
        )
        actual = (
            assessment.question.source, assessment.question.target,
            assessment.question.relation_asked, assessment.question.answer_required,
        )
        if actual != expected:
            raise StoryContextAnalysisOutputValidationError(
                "causalAssessment question does not match the Core-owned causalQuestion"
            )
        references = [assertion.evidence_reference.reference for assertion in assessment.evidence_assertions]
        unknown = set(references) - allowed_refs
        if unknown:
            raise StoryContextAnalysisUnknownReferenceError(
                f"causalAssessment references unknown evidence: {sorted(unknown)}"
            )
        keys = [
            (assertion.evidence_reference.reference, assertion.locator.model_dump_json())
            for assertion in assessment.evidence_assertions
        ]
        if len(keys) != len(set(keys)):
            raise StoryContextAnalysisOutputValidationError("causalAssessment contains duplicate assertions")
        if assessment.classification is CausalClassification.EXPLICITLY_DOCUMENTED:
            if not any(
                assertion.assertion_role is CausalEvidenceRole.DIRECT_RELATIONSHIP_STATEMENT
                for assertion in assessment.evidence_assertions
            ):
                raise StoryContextAnalysisSemanticSupportError(
                    "EXPLICITLY_DOCUMENTED requires a direct evidence assertion"
                )
        if assessment.classification is CausalClassification.STRONGLY_SUPPORTED:
            distinct_references = {
                assertion.evidence_reference.reference
                for assertion in assessment.evidence_assertions
            }
            if len(distinct_references) < 2:
                raise StoryContextAnalysisSemanticSupportError(
                    "STRONGLY_SUPPORTED requires two distinct evidence assertions"
                )

    async def _send_failure(
        self,
        submission: AiTaskSubmissionRequest,
        external_job_id: UUID,
        error_code: str,
        error: Exception,
        prompt: Prompt | None = None,
        traces: InteractionTraceCollector | None = None,
        investigation_stop_reason: str | None = None,
        protocol_events: list[dict[str, object]] | None = None,
        *,
        timing: InvestigationTiming | None = None,
    ) -> None:
        output_unknown = (
            error_code == LogicalDeadlineExceeded.failure_code and traces is not None
            and any(trace.output_tokens is None for trace in traces.traces)
        )
        await self._send_result(
            submission,
            AiTaskResultRequest(
                correlation_id=submission.correlation_id,
                external_job_id=str(external_job_id),
                status=AiTaskResultStatus.FAILED,
                completed_at=datetime.now(timezone.utc),
                proposals=[],
                error=AiTaskResultError(
                    code=error_code,
                    message=self._callback_error_message(error),
                ),
                prompt_execution=(
                    self._execution_metadata(prompt)
                    if prompt is not None
                    else self._failure_execution_metadata(submission)
                ),
                investigation_stop_reason=investigation_stop_reason,
                investigation_protocol=(
                    self._protocol_trace(submission, protocol_events, traces)
                    if protocol_events is not None else None
                ),
                investigation_provider_generation_count=len(traces.traces) if traces else None,
                investigation_provider_elapsed_millis=(
                    sum(trace.duration_ms for trace in traces.traces) if traces else None
                ),
                investigation_provider_output_tokens=(
                    self._provider_output_tokens(traces) if traces and not output_unknown else None
                ),
                interaction_traces=traces.traces if traces else [],
                evaluation_accounting=(
                    traces.evaluation_accounting()
                    if traces is not None and hasattr(traces, "evaluation_accounting") else None
                ),
            ), timing=timing,
        )

    async def _send_result(self, submission, result, *, timing: InvestigationTiming | None) -> None:
        if timing is None:
            await self._callback_client.send_result(submission.ai_task_id, submission.correlation_id, result)
            return
        try:
            async with logical_operation(timing.callback_deadline()):
                await self._callback_client.send_result(
                    submission.ai_task_id, submission.correlation_id, result
                )
        except Exception:
            # Core may already have accepted this payload. Never follow it
            # with a different terminal result or renew its callback deadline.
            logger.warning("Investigation callback not acknowledged taskId=%s",
                           submission.ai_task_id, exc_info=True)

    @staticmethod
    def _append_protocol_event(
        events: list[dict[str, object]], event_type: str, *,
        action_id: str | None = None, capability: str | None = None,
        rejection_code: str | None = None,
        stop_reason: str | None = None,
    ) -> None:
        if len(events) >= 256:
            raise _InvestigationTerminal("BUDGET_EXHAUSTED")
        event: dict[str, object] = {"sequence": len(events), "eventType": event_type}
        if action_id is not None:
            event["actionId"] = action_id
        if capability is not None:
            event["capability"] = capability
        if rejection_code is not None:
            event["rejectionCode"] = rejection_code
        if stop_reason is not None:
            event["stopReason"] = stop_reason
        events.append(event)

    @staticmethod
    def _protocol_trace(
        submission: AiTaskSubmissionRequest, events: list[dict[str, object]], traces=None,
    ) -> dict[str, object]:
        investigation = submission.metadata.get("investigation")
        if not isinstance(investigation, dict) or not investigation.get("executionId"):
            raise _InvestigationTerminal("INVESTIGATION_STATE_INVALID")
        protocol_trace = {
            "contractVersion": (
                "story-context-investigation-trace/v2"
                if StoryContextAnalysisGenerationService._investigation_protocol_version(submission)
                == INVESTIGATION_PROTOCOL_V3
                else "story-context-investigation-trace/v1"
            ),
            "aiTaskId": str(submission.ai_task_id),
            "executionId": str(investigation["executionId"]),
            "correlationId": str(submission.correlation_id),
            "events": list(events),
        }
        if StoryContextAnalysisGenerationService._investigation_protocol_version(submission) == INVESTIGATION_PROTOCOL_V3:
            measured = getattr(traces, "serialized_prompt_utf8_bytes", None)
            if isinstance(measured, list) and measured and all(
                isinstance(value, int) and not isinstance(value, bool) and value >= 0
                for value in measured
            ):
                protocol_trace["serializationAccounting"] = {
                    "measure": "SERIALIZED_PROMPT_UTF8_BYTES",
                    "measurementStatus": "MEASURED",
                    "perGeneration": list(measured),
                    "cumulative": sum(measured),
                }
            else:
                protocol_trace["serializationAccounting"] = {
                    "measure": "SERIALIZED_PROMPT_UTF8_BYTES",
                    "measurementStatus": "UNKNOWN",
                    "perGeneration": None,
                    "cumulative": None,
                }
            protocol_trace["attemptAccounting"] = (
                StoryContextAnalysisGenerationService._attempt_accounting(traces)
            )
        return protocol_trace

    @staticmethod
    def _attempt_accounting(traces) -> dict[str, object]:
        """Expose existing counters and label unavailable boundaries explicitly."""
        generations = getattr(traces, "traces", None)
        logical = len(generations) if isinstance(generations, list) else None
        provider_elapsed = None
        input_tokens = output_tokens = None
        if isinstance(generations, list):
            durations = [getattr(item, "duration_ms", None) for item in generations]
            if all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                   for value in durations):
                provider_elapsed = sum(durations)
            inputs = [getattr(item, "input_tokens", None) for item in generations]
            outputs = [getattr(item, "output_tokens", None) for item in generations]
            if all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                   for value in inputs):
                input_tokens = sum(inputs)
            if all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                   for value in outputs):
                output_tokens = sum(outputs)
        evaluation = getattr(traces, "evaluation_accounting", None)
        evaluation = evaluation() if callable(evaluation) else None

        def metric(value, *, status=None):
            resolved_status = status or ("MEASURED" if value is not None else "UNKNOWN")
            return {"value": value, "measurementStatus": resolved_status}

        evaluation = evaluation if isinstance(evaluation, dict) else {}
        return {
            "logicalGenerations": metric(logical),
            "providerCalls": metric(evaluation.get("providerCalls")),
            "providerRetries": metric(evaluation.get("providerRetries")),
            "networkAttempts": metric(evaluation.get("networkAttempts")),
            "oauthRefreshAttempts": metric(None),
            "callbackAttempts": metric(None),
            "providerElapsedMillis": metric(provider_elapsed),
            "coreActionRoundTripElapsedMillis": metric(
                getattr(traces, "core_action_round_trip_elapsed_millis", 0)
                if isinstance(generations, list) else None
            ),
            "cumulativeElapsedMillis": metric(evaluation.get("elapsedMillis")),
            "providerInputTokens": metric(input_tokens),
            "providerOutputTokens": metric(output_tokens),
        }

    @staticmethod
    def _investigation_stop_reason(error_code: str) -> str:
        if error_code in {"BUDGET_EXHAUSTED", LogicalDeadlineExceeded.failure_code}:
            return "BUDGET_EXHAUSTED"
        if error_code == "INVESTIGATION_INCOMPLETE_NO_EVIDENCE":
            return "NO_RELEVANT_EVIDENCE"
        if error_code in {"INVESTIGATION_ACTION_REJECTED", "ACTION_REJECTED"}:
            return "ACTION_REJECTED"
        if error_code in {"PROVIDER_INCOMPLETE_RESPONSE", "PROVIDER_INCOMPLETE"}:
            return "PROVIDER_INCOMPLETE"
        return "VALIDATION_FAILED"

    @staticmethod
    def _provider_output_tokens(traces) -> int:
        value = getattr(traces, "provider_output_tokens", None)
        if isinstance(value, int):
            return value
        return sum(
            trace.output_tokens for trace in traces.traces
            if isinstance(trace.output_tokens, int) and trace.output_tokens >= 0
        )

    @staticmethod
    def _callback_error_code(error: Exception, fallback: str = "INVALID_LLM_OUTPUT") -> str:
        if getattr(error, "incomplete_reason", None):
            return "PROVIDER_INCOMPLETE_RESPONSE"
        failure_code = getattr(error, "failure_code", None)
        if isinstance(failure_code, str) and failure_code:
            return failure_code[:100]
        return fallback

    @staticmethod
    def _callback_error_message(error: Exception) -> str:
        if getattr(error, "incomplete_reason", None) or getattr(error, "failure_category", None) == "PROVIDER_INCOMPLETE":
            return "Provider response was incomplete; no retry was attempted."
        if getattr(error, "failure_category", None) == "GROUNDING_ERROR":
            return "Grounding validation failed; inspect the bounded interaction trace diagnostics."
        if getattr(error, "failure_category", None) == "STRUCTURAL_CONTRACT_ERROR":
            return "Structured output contract validation failed."
        if getattr(error, "code", None) == "INVESTIGATION_INCOMPLETE_NO_EVIDENCE":
            return f"Investigation completed without citable evidence: {str(error)[:300]}"
        return "LLM output validation failed."

    def _failure_execution_metadata(
        self, submission: AiTaskSubmissionRequest
    ) -> PromptExecutionMetadata:
        """Build a valid identity echo when prompt construction never completed.

        Core owns these identities and requires them on every Story Context
        callback, including failures. Provider/prompt fields are deliberately
        marked unavailable because no prompt was rendered.
        """
        metadata = submission.metadata
        context_digest = submission.context_digest or metadata.get("contextDigest")
        projection_digest = submission.projection_digest or metadata.get("projectionDigest")
        if not isinstance(context_digest, str) or not isinstance(projection_digest, str):
            raise ValueError("Prompt construction failure cannot preserve Core identities")
        selection_digest = submission.selection_digest or metadata.get("selectionDigest")
        return PromptExecutionMetadata(
            prompt_version=submission.intent.prompt_template,
            provider="unavailable",
            model_identifier="unavailable",
            prompt_content_digest=hashlib.sha256(
                f"prompt-construction-failure:{submission.correlation_id}".encode()
            ).hexdigest(),
            context_digest=context_digest,
            selection_digest=selection_digest,
            projection_digest=projection_digest,
            projection_version=metadata.get("projectionVersion"),
            scope=metadata.get("scope"),
            freshness=metadata.get("freshness"),
            grounding_digest=metadata.get("groundingDigest"),
            protocol_version="story-context-agent-protocol/v1",
        )

    def _execution_metadata(self, prompt: Prompt) -> PromptExecutionMetadata:
        return PromptExecutionMetadata(
            prompt_version=prompt.prompt_version,
            provider=self._provider.provider_name,
            model_identifier=self._provider.model_identifier,
            prompt_content_digest=prompt.content_digest,
            context_digest=prompt.traceability.context_digest,
            selection_digest=prompt.traceability.selection_digest,
            projection_digest=prompt.traceability.projection_digest,
            projection_version=prompt.traceability.projection_version,
            scope=prompt.traceability.scope,
            freshness=prompt.traceability.freshness,
            grounding_digest=prompt.traceability.grounding_digest,
            protocol_version="story-context-agent-protocol/v1",
        )
