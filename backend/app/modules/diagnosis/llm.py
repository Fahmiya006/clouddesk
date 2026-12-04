"""Optional AI providers with free tiers: Google Gemini and Groq.

Each provider sends one prompt and returns the model's text. Keys come from settings
(GEMINI_API_KEY / GROQ_API_KEY in .env) and are only ever put in request HEADERS,
never in URLs or logs. Any failure raises LLMError, and the caller falls back.
"""

import json
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
CONFIDENCE = ("low", "medium", "high")


class LLMError(Exception):
    pass


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, prompt: str) -> str: ...


def _post(url: str, headers: dict, body: dict, timeout: float, provider: str) -> dict:
    try:
        response = httpx.post(url, headers=headers, json=body, timeout=timeout)
    except httpx.HTTPError as exc:
        logger.warning("%s request failed: %s", provider, type(exc).__name__)
        raise LLMError(f"{provider} unreachable") from None
    if response.status_code != 200:
        # Log only the status code: error bodies can echo parts of the request.
        logger.warning("%s returned HTTP %s", provider, response.status_code)
        raise LLMError(f"{provider} returned HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise LLMError(f"{provider} returned invalid JSON") from None


@dataclass
class Gemini:
    api_key: str
    model: str
    timeout: float
    name: str = "gemini"

    def complete(self, system: str, prompt: str) -> str:
        data = _post(
            GEMINI_URL.format(model=self.model),
            {"x-goog-api-key": self.api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
            },
            self.timeout,
            "Gemini",
        )
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("Gemini returned no text") from None


@dataclass
class Groq:
    api_key: str
    model: str
    timeout: float
    name: str = "groq"

    def complete(self, system: str, prompt: str) -> str:
        data = _post(
            GROQ_URL,
            {"authorization": f"Bearer {self.api_key}"},
            {
                "model": self.model,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
            self.timeout,
            "Groq",
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("Groq returned no text") from None


def providers(settings: Settings) -> list[Provider]:
    """Configured providers, in the order to try them. Empty = no AI configured."""
    found: list[Provider] = []
    timeout = settings.llm_timeout_seconds
    if settings.gemini_api_key and settings.gemini_api_key.get_secret_value().strip():
        key = settings.gemini_api_key.get_secret_value().strip()
        found.append(Gemini(key, settings.gemini_model, timeout))
    if settings.groq_api_key and settings.groq_api_key.get_secret_value().strip():
        found.append(
            Groq(settings.groq_api_key.get_secret_value().strip(), settings.groq_model, timeout)
        )
    return found


def _clean(value, limit: int) -> str:
    return str(value).strip()[:limit]


def parse_diagnosis(text: str) -> dict:
    """Check the model's JSON answer and keep only the fields we expect, with size limits."""
    text = text.strip()
    if text.startswith("```"):  # some models wrap JSON in a code block
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise LLMError("Model answer was not JSON") from None
    if not isinstance(data, dict) or not str(data.get("root_cause", "")).strip():
        raise LLMError("Model answer had no root cause")
    fixes = data.get("suggested_fix") or []
    if isinstance(fixes, str):
        fixes = [fixes]
    evidence = data.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]
    confidence = str(data.get("confidence", "low")).lower()
    return {
        "root_cause": _clean(data["root_cause"], 1000),
        "suggested_fix": [_clean(f, 300) for f in fixes if str(f).strip()][:6],
        "confidence": confidence if confidence in CONFIDENCE else "low",
        "evidence": [_clean(e, 300) for e in evidence if str(e).strip()][:6],
    }
