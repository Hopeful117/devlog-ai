from datetime import datetime
from uuid import UUID

from pydantic import Field, StrictInt, field_validator

from app.schemas.ai_task import ContractModel


class QueryUnderstandingRequest(ContractModel):
    execution_id: UUID = Field(alias="executionId")
    credential_binding_id: UUID = Field(alias="credentialBindingId")
    provider: str = Field(min_length=1)
    model_identifier: str = Field(alias="modelIdentifier", min_length=1)
    allowed_parameters: dict = Field(alias="allowedParameters", default_factory=dict)
    question: str = Field(min_length=1, max_length=2000)
    question_digest: str = Field(alias="questionDigest", min_length=64, max_length=64)
    contract_version: str = Field(alias="contractVersion", pattern=r"^query-understanding/v1$")
    deadline_at: datetime = Field(alias="deadlineAt")


class QueryUnderstandingResult(ContractModel):
    reformulation: str = Field(min_length=1, max_length=500)
    concepts: list[str] = Field(min_length=1, max_length=8)

    @field_validator("concepts")
    @classmethod
    def validate_concepts(cls, values: list[str]) -> list[str]:
        if any(not value.strip() or len(value) > 120 for value in values):
            raise ValueError("concepts must be non-blank and at most 120 characters")
        return [value.strip() for value in values]
