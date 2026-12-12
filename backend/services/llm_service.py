"""Bounded Groq chat completions for a single grounded response."""
import asyncio
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PRIMARY_MODEL = "openai/gpt-oss-20b"
MODELS = (PRIMARY_MODEL, "openai/gpt-oss-120b", "qwen/qwen3.8-27b")
OUTPUT_TOKENS = 1024
MAX_CONCURRENT_CALLS = 2
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=420)
    evidence_id: str = Field(min_length=1, max_length=8)
    quote: str = Field(min_length=8, max_length=320)


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["answered", "abstained"]
    claims: list[DraftClaim] = Field(max_length=4)


class Usage(BaseModel):
    prompt_tokens: int | None = Field(default=None, ge=0, strict=True)
    completion_tokens: int | None = Field(default=None, ge=0, strict=True)
    total_tokens: int | None = Field(default=None, ge=0, strict=True)


# Keep wire constraints portable. Pydantic applies length and count checks locally.
def wire_schema():
    schema = Draft.model_json_schema()
    for definition in [schema, *schema.get("$defs", {}).values()]:
        for prop in definition.get("properties", {}).values():
            for keyword in ("minLength", "maxLength", "maxItems"):
                prop.pop(keyword, None)
    return schema


@dataclass(frozen=True)
class Completion:
    draft: Draft
    usage: Usage | None


class ProviderFailure(Exception):
    """A public failure code that never contains provider response text."""


class GroqClient:
    def __init__(self, api_key: str, model: str, transport=None, *, request_budget=100, token_budget=100000):
        if not api_key.strip() or model not in MODELS:
            raise ValueError("Invalid Groq configuration")
        if request_budget < 1 or token_budget < 1:
            raise ValueError("Generation budgets must be positive")
        self.model = model
        self._request_budget = request_budget
        self._token_budget = token_budget
        self._day = None
        self._requests = 0
        self._tokens = 0
        self._active = 0
        self._http = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(12, connect=3), follow_redirects=False,
            trust_env=False, transport=transport,
        )

    @classmethod
    def from_env(cls):
        key = os.getenv("LLM_API_KEY", "").strip()
        if not key or os.getenv("LLM_FREE_PLAN_CONFIRMED") != "1":
            return None
        return cls(key, os.getenv("LLM_MODEL", PRIMARY_MODEL),
                   request_budget=int(os.getenv("LLM_DAILY_REQUESTS", "100")),
                   token_budget=int(os.getenv("LLM_DAILY_TOKENS", "100000")))

    async def close(self):
        await self._http.aclose()

    async def complete(self, messages) -> Completion:
        # Admit up to the documented concurrency without an internal wait queue.
        if self._active >= MAX_CONCURRENT_CALLS:
            raise ProviderFailure("provider_busy")
        # Reserve before the first await so concurrent requests cannot overbook this worker.
        self._active += 1
        try:
            day = datetime.now(timezone.utc).date()
            if day != self._day:
                self._day, self._requests, self._tokens = day, 0, 0
            reserve = len(json.dumps(messages, ensure_ascii=False).encode("utf-8")) + 1024 + OUTPUT_TOKENS
            if self._requests >= self._request_budget or self._tokens + reserve > self._token_budget:
                raise ProviderFailure("provider_budget_exhausted")
            self._requests += 1
            self._tokens += reserve
            try:
                async with asyncio.timeout(15):
                    payload = {
                        "model": self.model, "messages": messages, "temperature": 0,
                        "max_completion_tokens": OUTPUT_TOKENS,
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": "grounded_answer", "strict": True, "schema": wire_schema(),
                            },
                        },
                    }
                    if self.model.startswith("openai/gpt-oss-"):
                        payload["reasoning_effort"] = "low"
                    async with self._http.stream("POST", GROQ_URL, json=payload) as response:
                        if response.status_code == 429:
                            raise ProviderFailure("provider_rate_limited")
                        if response.status_code != 200:
                            raise ProviderFailure("provider_unavailable")
                        raw = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=8192):
                            raw.extend(chunk)
                            if len(raw) > 65536:
                                raise ProviderFailure("invalid_provider_output")
            except (httpx.TimeoutException, TimeoutError):
                raise ProviderFailure("provider_timeout") from None
            except httpx.HTTPError:
                raise ProviderFailure("provider_unavailable") from None

            try:
                body = json.loads(raw)
                choice = body["choices"][0]
                if choice["finish_reason"] != "stop":
                    raise ValueError("Incomplete response")
                draft = Draft.model_validate_json(choice["message"]["content"])
            except (IndexError, KeyError, TypeError, ValueError):
                raise ProviderFailure("invalid_provider_output") from None
            try:
                usage = Usage.model_validate(body["usage"]) if body.get("usage") is not None else None
            except ValidationError:
                usage = None
            if usage is not None and usage.total_tokens is not None and self._day == day:
                self._tokens += usage.total_tokens - reserve
            return Completion(draft, usage)
        finally:
            self._active -= 1
