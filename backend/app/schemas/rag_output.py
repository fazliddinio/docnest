"""Structured RAG generation output schema."""

from __future__ import annotations

from pydantic import Field, field_validator, model_validator

from app.schemas.common import BaseSchema
from app.services.prompts import REFUSAL_MESSAGE


class RAGGenerationOutput(BaseSchema):
    """JSON object returned by the RAG LLM."""

    answer: str = Field(..., min_length=1, max_length=8000)
    citations: list[str] = Field(default_factory=list)
    refused: bool = False

    @field_validator("citations")
    @classmethod
    def validate_citation_refs(cls, refs: list[str]) -> list[str]:
        for ref in refs:
            if ref.count(":") != 1:
                raise ValueError(f"invalid citation ref format: {ref!r}")
        return refs

    @model_validator(mode="after")
    def validate_refusal_consistency(self) -> RAGGenerationOutput:
        if self.refused and REFUSAL_MESSAGE not in self.answer:
            raise ValueError("refused answers must use the standard refusal message")
        if self.refused and self.citations:
            raise ValueError("refused answers must have empty citations")
        return self
