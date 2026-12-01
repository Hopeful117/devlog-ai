from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderEmbeddingResult:
    embeddings: list[list[float]]
    provider: str
    requested_model: str
    resolved_model: str
    provider_declared_model: str | None
    identity_provenance: str
    vector_space_format: str = "default-v1"
