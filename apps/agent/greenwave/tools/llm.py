"""OpenAI wrapper with disk-backed caching.

In mock mode this never calls OpenAI — it returns the mock fixture for the
caller's response model from `mocks.py`. In live mode it uses Structured
Outputs (`response_format=<pydantic model>`) so we get a validated instance
back.
"""

from __future__ import annotations

import hashlib
import json
from typing import TypeVar

import structlog
from openai import AsyncOpenAI
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from greenwave.config import settings
from greenwave.tools.db import get_llm_cache, set_llm_cache

log = structlog.get_logger()

T = TypeVar("T", bound=BaseModel)

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI | None:
    global _client
    if _client is None and settings.openai_api_key:
        _client = AsyncOpenAI(api_key=settings.openai_api_key)
    return _client


def _cache_key(model_name: str, system: str, user: str, response_model_name: str) -> str:
    payload = f"{model_name}|{response_model_name}|{system}|{user}"
    return hashlib.sha256(payload.encode()).hexdigest()


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
async def _call_openai_structured(
    client: AsyncOpenAI,
    model_name: str,
    system: str,
    user: str,
    response_model: type[T],
) -> T:
    response = await client.beta.chat.completions.parse(
        model=model_name,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format=response_model,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("OpenAI returned no parsed content")
    return parsed


async def call_llm(
    *,
    system: str,
    user: str,
    response_model: type[T],
    tier: str = "cheap",
) -> T:
    """Call the LLM with a Pydantic response model. Caches by (model, prompt) hash.

    `tier="cheap"` → gpt-4o-mini. `tier="smart"` → gpt-4.1.
    """
    model_name = settings.openai_model_smart if tier == "smart" else settings.openai_model_cheap
    key = _cache_key(model_name, system, user, response_model.__name__)

    cached = await get_llm_cache(key)
    if cached is not None:
        log.debug("llm.cache_hit", model=model_name, response=response_model.__name__)
        return response_model.model_validate(cached)

    if settings.is_mock or not settings.openai_api_key:
        # Mock mode: defer to mocks.py for a deterministic instance.
        from greenwave.tools.mocks_lookup import mock_for_model

        result = mock_for_model(response_model)
        await set_llm_cache(key, model_name, result.model_dump(mode="json"))
        return result

    client = _get_client()
    if client is None:
        raise RuntimeError("OPENAI_API_KEY not configured")

    result = await _call_openai_structured(client, model_name, system, user, response_model)
    await set_llm_cache(key, model_name, json.loads(result.model_dump_json()))
    return result
