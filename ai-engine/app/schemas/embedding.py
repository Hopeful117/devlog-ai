from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingRole(str, Enum):
    DOCUMENT = "DOCUMENT"
    QUERY = "QUERY"


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texts: list[str] = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=100)
    # Optional only during the rolling migration window for providers that
    # ignore retrieval role. Gemini requires it before making a provider call.
    role: EmbeddingRole | None = None


class EmbeddingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embeddings: list[list[float]]
    # `model` remains the requested-model compatibility alias.
    model: str
    dimensions: int
    configured_provider: str
    requested_model: str
    resolved_model: str
    provider_declared_model: str | None = None
    identity_provenance: str
    vector_space_id: str
    # Versioned role-transformation profile; Java Core derives the authoritative
    # vector-space identity from this and the other reported facts (Story 0268).
    vector_space_profile: str


class EmbeddingConfigurationResponse(BaseModel):
    """Story 0270 D4: provider-call-free description; never carries a credential."""

    model_config = ConfigDict(extra="forbid")

    configured_provider: str | None
    requested_model: str | None
    resolved_model: str | None
    dimensions: int | None
    vector_space_profile: str | None
    credential_configured: bool
