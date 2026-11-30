import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from app.providers.base import GenerationPolicy, LlmProvider, Prompt, PromptTraceability
from app.schemas.query_understanding import QueryUnderstandingRequest, QueryUnderstandingResult
from app.services.binding_registry import BindingRegistry
from app.services.provider_identity import engine_provider


SYSTEM_MESSAGE = (
    "You are a bounded query understanding component. Return only a short "
    "reformulation and a short ordered list of search concepts. Do not return "
    "digests, identifiers, provenance, evidence, citations, scope, or metadata. "
    "Do not answer the question and do not invent project facts."
)


@dataclass
class QueryUnderstandingService:
    provider: LlmProvider
    binding_registry: BindingRegistry

    async def understand(self, request: QueryUnderstandingRequest) -> QueryUnderstandingResult:
        self.binding_registry.resolve(
            request.credential_binding_id,
            request.execution_id,
            engine_provider(request.provider),
        )
        canonical = json.dumps(
            {"question": request.question, "contractVersion": request.contract_version},
            sort_keys=True,
            separators=(",", ":"),
        )
        prompt = Prompt(
            prompt_id=str(request.execution_id),
            prompt_version="query-understanding-prompt-v1",
            intent_id="query-understanding",
            intent_version="v1",
            system_message=SYSTEM_MESSAGE,
            user_message=request.question,
            expected_output_schema=QueryUnderstandingResult.model_json_schema(),
            generation_policy=GenerationPolicy(
                maximum_insight_count=0,
                maximum_output_size=2_000,
                structured_output_required=True,
            ),
            traceability=PromptTraceability(
                request_id=str(request.execution_id),
                correlation_id=str(request.execution_id),
                ai_task_id=str(request.execution_id),
                analysis_id=str(request.execution_id),
                intent_id="query-understanding",
                intent_version="v1",
                context_digest=request.question_digest,
                analysis_context_id=None,
                profile_id=None,
                profile_version=None,
                protocol_version="query-understanding/v1",
            ),
            content_digest=hashlib.sha256(canonical.encode()).hexdigest(),
            generation_parameters=request.allowed_parameters,
            model_identifier=request.model_identifier,
        )
        if request.provider not in {"openai_chatgpt", "chatgpt"}:
            raise ValueError("Query Understanding requires the ChatGPT OAuth provider")
        return await self.provider.generate_structured(prompt, QueryUnderstandingResult)
