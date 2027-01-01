from functools import lru_cache
from dataclasses import replace

from app.clients.core_callback_client import CoreCallbackClient
from app.core.config import Settings, get_settings
from app.prompts.insight import InsightPromptBuilder
from app.prompts.deliverable import DeliverablePromptBuilder
from app.prompts.story_context_analysis import StoryContextAnalysisPromptBuilder
from app.providers.base import LlmProvider
from app.providers.mock import MockLlmProvider
from app.providers.openai import OpenAiLlmProvider
from app.providers.gemini_embeddings import GeminiEmbeddingProvider
from app.providers.gemini import GeminiLlmProvider
from app.providers.anthropic import AnthropicLlmProvider
from app.providers.openrouter import OpenRouterLlmProvider
from app.providers.chatgpt import OpenAiChatGptProvider
from app.services.embedding_service import (
    EmbeddingCapabilityNotConfigured,
    EmbeddingService,
)
from app.services.insight_generation_service import InsightGenerationService
from app.services.task_processing_service import AiTaskProcessingService
from app.services.deliverable_generation_service import DeliverableGenerationService
from app.services.story_context_analysis_generation_service import StoryContextAnalysisGenerationService
from app.services.query_understanding_service import QueryUnderstandingService
from app.prompts.engineering_event import EngineeringEventPromptBuilder
from app.prompts.decision import EngineeringDecisionPromptBuilder
from app.services.engineering_event_generation_service import EngineeringEventGenerationService
from app.services.decision_generation_service import EngineeringDecisionGenerationService
from app.core.story_context_timing import generation_limit_seconds
from app.security.credential_store import EncryptedCredentialStore
from app.security.credential_resolver import ProviderCredentialResolver
from app.api.bindings import get_binding_registry
from app.providers.unavailable import UnconfiguredLlmProvider
from app.services.provider_identity import engine_provider


def build_llm_provider(settings: Settings) -> LlmProvider:
    provider = _build_llm_provider(settings)
    provider.story_context_output_ceiling = settings.llm_story_context_output_ceiling
    return provider


def _build_llm_provider(settings: Settings) -> LlmProvider:
    if settings.llm_provider is None:
        return UnconfiguredLlmProvider()
    if settings.llm_provider == "mock":
        return MockLlmProvider()
    if settings.llm_provider == "openai":
        if settings.llm_api_key is None:
            raise ValueError("LLM_API_KEY is required for the OpenAI provider")
        return OpenAiLlmProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            max_retries=settings.llm_max_retries,
        )
    if settings.llm_provider == "openai_chatgpt":
        return OpenAiChatGptProvider(
            resolver=get_credential_resolver(),
            endpoint=settings.chatgpt_responses_endpoint,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            token_endpoint=settings.chatgpt_token_endpoint,
            client_id=settings.chatgpt_client_id,
            resource=settings.chatgpt_resource,
            max_output_tokens=settings.llm_max_output_tokens,
        )
    if settings.llm_provider == "gemini":
        if settings.llm_api_key is None:
            raise ValueError("A Gemini API key is required for the Gemini provider")
        return GeminiLlmProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            max_retries=settings.llm_max_retries,
        )
    if settings.llm_provider == "anthropic":
        if settings.llm_api_key is None and not settings.anthropic_user_credentials:
            raise ValueError("An Anthropic API key is required for the Anthropic provider")
        return AnthropicLlmProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            max_retries=settings.llm_max_retries,
            workspace_id=settings.anthropic_workspace_id,
            resolver=get_credential_resolver() if settings.anthropic_user_credentials else None,
        )
    if settings.llm_provider == "openrouter":
        if settings.llm_api_key is None:
            raise ValueError("An OpenRouter API key is required for the OpenRouter provider")
        return OpenRouterLlmProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            max_retries=settings.llm_max_retries,
        )
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")


def build_task_processing_service_for_request(request) -> AiTaskProcessingService:
    """Build the existing task pipeline for the Core-authorized task identity."""
    settings = get_settings()
    if request.credential_binding_id is None:
        if settings.llm_provider is None:
            raise ValueError("No LLM provider is configured")
        return _build_task_processing_service(settings)
    if request.provider is None or request.model_identifier is None:
        raise ValueError("Core-authorized provider and model are required")
    provider = engine_provider(request.provider)
    request_settings = settings_for_bound_provider(
        settings, provider, request.model_identifier
    )
    return _build_task_processing_service(request_settings)


def settings_for_bound_provider(
    settings: Settings, provider: str, model_identifier: str
) -> Settings:
    provider = engine_provider(provider)
    if provider == "chatgpt":
        provider = "openai_chatgpt"
    if provider not in {"openai_chatgpt", "anthropic"}:
        raise ValueError("Provider is not supported for user-bound task execution")
    return replace(
        settings,
        llm_provider=provider,
        llm_model=model_identifier,
        anthropic_user_credentials=(provider == "anthropic"),
    )


@lru_cache
def get_task_processing_service() -> AiTaskProcessingService:
    return _build_task_processing_service(get_settings())


def _build_task_processing_service(settings: Settings) -> AiTaskProcessingService:
    callback_client = CoreCallbackClient(
        settings.core_base_url,
        callback_secret=settings.sca_callback_secret,
        timeout=settings.core_callback_timeout_seconds,
        investigation_action_timeout=settings.core_investigation_action_timeout_seconds,
        max_attempts=settings.core_callback_max_attempts,
        initial_delay_ms=settings.core_callback_initial_delay_ms,
        max_delay_ms=settings.core_callback_max_delay_ms,
    )
    insight_service = InsightGenerationService(
        provider=build_llm_provider(settings),
        prompt_builder=InsightPromptBuilder(),
        callback_client=callback_client,
    )
    event_service = EngineeringEventGenerationService(
        provider=build_llm_provider(settings), prompt_builder=EngineeringEventPromptBuilder(),
        callback_client=callback_client)
    decision_service = EngineeringDecisionGenerationService(
        provider=build_llm_provider(settings),
        prompt_builder=EngineeringDecisionPromptBuilder(),
        callback_client=callback_client,
    )
    story_context_analysis_service = StoryContextAnalysisGenerationService(
        provider=build_llm_provider(settings),
        prompt_builder=StoryContextAnalysisPromptBuilder(),
        callback_client=callback_client,
        generation_limit=generation_limit_seconds(
            settings.llm_provider, settings.llm_timeout_seconds, settings.llm_max_retries
        ),
    )
    return AiTaskProcessingService(
        insight_service, callback_client, event_service, decision_service,
        story_context_analysis_service, get_binding_registry()
    )


@lru_cache
def get_credential_store() -> EncryptedCredentialStore:
    settings = get_settings()
    return EncryptedCredentialStore(
        settings.credential_store_path,
        settings.credential_encryption_key,
    )


@lru_cache
def get_credential_resolver() -> ProviderCredentialResolver:
    return ProviderCredentialResolver(get_binding_registry(), get_credential_store())


def get_embedding_service() -> EmbeddingService:
    settings = get_settings()
    if settings.embedding_provider is not None:
        if settings.embedding_provider not in {"openai", "gemini"}:
            raise ValueError("Unsupported EMBEDDING_PROVIDER configuration")
        if not settings.embedding_api_key or not settings.embedding_api_key.strip():
            raise ValueError("EMBEDDING_API_KEY is required when an independent embedding provider is configured")
        if settings.embedding_provider == "gemini":
            return EmbeddingService(
                provider=GeminiEmbeddingProvider(
                    api_key=settings.embedding_api_key,
                    timeout_seconds=settings.llm_timeout_seconds,
                )
            )
        provider = OpenAiLlmProvider(
            api_key=settings.embedding_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
        return EmbeddingService(provider=provider)
    if settings.llm_provider == "openai":
        if settings.llm_api_key is None:
            raise ValueError("LLM_API_KEY is required for the OpenAI embedding provider")
        provider = OpenAiLlmProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
        return EmbeddingService(provider=provider)
    if settings.llm_provider == "openai_chatgpt":
        class UnavailableEmbeddingProvider:
            @property
            def embedding_model_identifier(self) -> str:
                return "unavailable"

            async def embed(self, texts: list[str], model: str) -> list[list[float]]:
                raise EmbeddingCapabilityNotConfigured(
                    "Embeddings require LLM_PROVIDER=openai with LLM_API_KEY; "
                    "ChatGPT OAuth is not an embeddings provider"
                )

        return EmbeddingService(provider=UnavailableEmbeddingProvider())
    if settings.llm_provider is None:
        class UnconfiguredEmbeddingProvider:
            @property
            def embedding_model_identifier(self) -> str:
                return "unconfigured"

            async def embed(self, texts: list[str], model: str) -> list[list[float]]:
                raise EmbeddingCapabilityNotConfigured(
                    "No embedding provider is configured"
                )

        return EmbeddingService(provider=UnconfiguredEmbeddingProvider())
    if settings.llm_provider == "mock":
        return EmbeddingService(provider=build_llm_provider(settings))
    if settings.llm_provider in {"gemini", "anthropic", "openrouter"}:
        class GenerationOnlyEmbeddingProvider:
            @property
            def embedding_model_identifier(self) -> str:
                return "unavailable"

            async def embed(self, texts: list[str], model: str) -> list[list[float]]:
                raise EmbeddingCapabilityNotConfigured(
                    f"{settings.llm_provider} is configured for generation only; "
                    "configure an independent embedding provider"
                )

        return EmbeddingService(provider=GenerationOnlyEmbeddingProvider())
    return EmbeddingService(provider=build_llm_provider(settings))


@lru_cache
def get_deliverable_generation_service() -> DeliverableGenerationService:
    settings = get_settings()
    return DeliverableGenerationService(
        provider=build_llm_provider(settings),
        prompt_builder=DeliverablePromptBuilder(),
    )


def get_query_understanding_service() -> QueryUnderstandingService:
    return QueryUnderstandingService(
        provider=build_llm_provider(get_settings()),
        binding_registry=get_binding_registry(),
    )
