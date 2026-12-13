"""Bounded Groq chat completions for a single grounded response."""
import asyncio
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PRIMARY_MODEL = "openai/gpt-oss-20b"
GPT_OSS_MODELS = (PRIMARY_MODEL, "openai/gpt-oss-120b")
MODELS = (*GPT_OSS_MODELS, "qwen/qwen3.8-27b")
OUTPUT_TOKENS = 1536
REASONING_EFFORTS = ("low", "medium", "high")
MAX_CONCURRENT_CALLS = 2
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class DraftCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str = Field(min_length=1, max_length=8)
    quote: str = Field(min_length=8, max_length=320)


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["source_statement", "synthesis"]
    text: str = Field(min_length=1, max_length=420)
    citations: list[DraftCitation] = Field(min_length=1, max_length=2)


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["answered", "abstained"]
    claims: list[DraftClaim] = Field(max_length=4)


class CompletionTokensDetails(BaseModel):
    reasoning_tokens: int | None = Field(default=None, ge=0, strict=True)


class Usage(BaseModel):
    prompt_tokens: int | None = Field(default=None, ge=0, strict=True)
    completion_tokens: int | None = Field(default=None, ge=0, strict=True)
    total_tokens: int | None = Field(default=None, ge=0, strict=True)
    completion_tokens_details: CompletionTokensDetails | None = None

    def accounted_tokens(self):
        components = None
        if self.prompt_tokens is not None and self.completion_tokens is not None:
            components = self.prompt_tokens + self.completion_tokens
        if self.total_tokens is None:
            return components
        return max(self.total_tokens, components or 0)


# Keep wire constraints portable. Pydantic applies length and count checks locally.
def wire_schema():
    schema = Draft.model_json_schema()
    for definition in [schema, *schema.get("$defs", {}).values()]:
        for prop in definition.get("properties", {}).values():
            for keyword in ("minLength", "maxLength", "minItems", "maxItems"):
                prop.pop(keyword, None)
    return schema


@dataclass(frozen=True)
class Completion:
    draft: Draft
    usage: Usage | None


class ProviderFailure(Exception):
    """A public failure code that never contains provider response text."""

    def __init__(self, code, *, usage=None, http_status=None):
        super().__init__(code)
        self.usage = usage
        self.http_status = http_status


def invalid_output(category, usage=None):
    # Categories are fixed literals. Never interpolate a provider payload or validation error.
    logging.getLogger("uvicorn.error").info("Grounded provider output rejected category=%s", category)
    code = "provider_output_limit" if category == "completion_truncated" else "invalid_provider_output"
    return ProviderFailure(code, usage=usage)


class GroqClient:
    def __init__(
        self, api_key: str, model: str, transport=None, *, request_budget=100, token_budget=100000,
        reasoning_effort="low", completion_tokens=OUTPUT_TOKENS,
    ):
        if not api_key.strip() or model not in MODELS:
            raise ValueError("Invalid Groq configuration")
        if request_budget < 1 or token_budget < 1:
            raise ValueError("Generation budgets must be positive")
        if reasoning_effort not in REASONING_EFFORTS or not 512 <= completion_tokens <= 4096:
            raise ValueError("Invalid reasoning effort or completion token limit")
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.completion_tokens = completion_tokens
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
        if os.getenv("LLM_FREE_PLAN_CONFIRMED") != "1":
            return None
        if os.getenv("RAG_CORPUS_MODE") == "1":
            if os.getenv("RAG_CORPUS_GENERATION") != "1":
                return None
            secret_file = os.getenv("LLM_API_KEY_FILE")
            if not secret_file:
                return None
            try:
                key = Path(secret_file).read_text(encoding="utf-8").strip()
            except (OSError, UnicodeError):
                raise ValueError("Unable to read the corpus provider secret") from None
            model = os.getenv("LLM_MODEL", PRIMARY_MODEL)
            if model not in GPT_OSS_MODELS:
                raise ValueError("Corpus generation requires a supported GPT-OSS model")
        else:
            key = os.getenv("LLM_API_KEY", "").strip()
            model = os.getenv("LLM_MODEL", PRIMARY_MODEL)
        if not key:
            return None
        return cls(key, model,
                   request_budget=int(os.getenv("LLM_DAILY_REQUESTS", "100")),
                   token_budget=int(os.getenv("LLM_DAILY_TOKENS", "100000")),
                   reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "low"),
                   completion_tokens=int(os.getenv("LLM_MAX_COMPLETION_TOKENS", str(OUTPUT_TOKENS))))

    async def close(self):
        await self._http.aclose()

    def estimate_reservation(self, messages):
        # Rough multilingual prompt estimate plus schema/framing and the maximum completion.
        message_bytes = len(json.dumps(messages, ensure_ascii=False).encode("utf-8"))
        return (message_bytes + 1) // 2 + 512 + self.completion_tokens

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
            reserve = self.estimate_reservation(messages)
            if self._requests >= self._request_budget or self._tokens + reserve > self._token_budget:
                logging.getLogger("uvicorn.error").info(
                    "Generation budget denied: UTC day=%s attempts=%d/%d tokens_charged_or_reserved=%d/%d "
                    "new_reservation=%d",
                    day, self._requests, self._request_budget, self._tokens, self._token_budget, reserve,
                )
                raise ProviderFailure("provider_budget_exhausted")
            self._requests += 1
            self._tokens += reserve
            try:
                async with asyncio.timeout(15):
                    payload = {
                        "model": self.model, "messages": messages, "temperature": 0,
                        "max_completion_tokens": self.completion_tokens,
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": "grounded_answer", "strict": True, "schema": wire_schema(),
                            },
                        },
                    }
                    if self.model in GPT_OSS_MODELS:
                        payload["reasoning_effort"] = self.reasoning_effort
                        payload["include_reasoning"] = False
                    async with self._http.stream("POST", GROQ_URL, json=payload) as response:
                        if response.status_code == 429:
                            if self._day == day:
                                self._tokens -= reserve
                            raise ProviderFailure("provider_rate_limited", http_status=429)
                        if response.status_code != 200:
                            raise ProviderFailure("provider_unavailable", http_status=response.status_code)
                        raw = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=8192):
                            raw.extend(chunk)
                            if len(raw) > 65536:
                                raise invalid_output("response_byte_limit")
            except (httpx.TimeoutException, TimeoutError):
                raise ProviderFailure("provider_timeout") from None
            except httpx.HTTPError:
                raise ProviderFailure("provider_unavailable") from None

            try:
                body = json.loads(raw)
            except (UnicodeError, ValueError):
                raise invalid_output("malformed_response_json") from None
            if not isinstance(body, dict):
                raise invalid_output("invalid_response_envelope")
            try:
                usage = Usage.model_validate(body["usage"]) if body.get("usage") is not None else None
            except ValidationError:
                usage = None
            actual = usage.accounted_tokens() if usage is not None else None
            if actual is not None and self._day == day:
                self._tokens += actual - reserve

            try:
                choice = body["choices"][0]
                finish = choice["finish_reason"]
            except (IndexError, KeyError, TypeError):
                raise invalid_output("invalid_response_envelope", usage) from None
            if finish == "length":
                raise invalid_output("completion_truncated", usage)
            if finish != "stop":
                raise invalid_output("unexpected_finish_reason", usage)
            try:
                message = choice["message"]
                content = message.get("content")
            except (KeyError, AttributeError):
                raise invalid_output("invalid_response_envelope", usage) from None
            if message.get("refusal"):
                raise invalid_output("provider_refusal", usage)
            if not isinstance(content, str) or not content.strip():
                raise invalid_output("missing_completion_content", usage)
            try:
                value = json.loads(content)
            except ValueError:
                raise invalid_output("malformed_completion_json", usage) from None
            try:
                draft = Draft.model_validate(value)
            except ValidationError as exc:
                bounded = {"string_too_short", "string_too_long", "too_short", "too_long"}
                exceeded = any(item["type"] in bounded for item in exc.errors(include_input=False))
                raise invalid_output("schema_bounds" if exceeded else "schema_shape", usage) from None
            return Completion(draft, usage)
        finally:
            self._active -= 1
