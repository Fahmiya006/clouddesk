"""Shape of an incident diagnosis."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Diagnosis(BaseModel):
    source: Literal["gemini", "groq", "rules"]  # who wrote the answer
    model: str | None  # the AI model, or None for the rule-based analyzer
    root_cause: str
    suggested_fix: list[str]
    confidence: Literal["low", "medium", "high"]
    evidence: list[str]
    generated_at: datetime
    note: str | None = None  # e.g. "AI was unavailable, so the built-in rules were used."
