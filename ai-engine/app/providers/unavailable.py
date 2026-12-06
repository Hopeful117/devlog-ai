from app.providers.base import Prompt, StructuredOutput


class ProviderNotConfigured(RuntimeError):
    """Raised when an explicitly requested AI capability has no provider."""


class UnconfiguredLlmProvider:
    provider_name = "unconfigured"
    model_identifier = "unconfigured"

    async def generate_structured(
        self, request: Prompt, response_model: type[StructuredOutput]
    ) -> StructuredOutput:
        raise ProviderNotConfigured("No LLM provider is configured")
