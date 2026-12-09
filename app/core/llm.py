"""The only entry point to the Claude API: model choice, budget cap, cache, cost journal."""

import logging
import time
from functools import lru_cache
from uuid import UUID

import anthropic
from anthropic.types import Message, MessageParam

from app.config import get_settings
from app.core import costs, events
from app.core.errors import BudgetExceeded, LlmRefused, LlmUnavailable
from app.core.queue import enqueue
from app.db import tenant_session
from app.models import LlmCall

logger = logging.getLogger(__name__)


@lru_cache
def get_client(api_key: str) -> anthropic.AsyncAnthropic:
    # The SDK retries connection errors, 429 and 5xx twice with exponential backoff.
    return anthropic.AsyncAnthropic(api_key=api_key, max_retries=2)


def _models(writer: bool, level: costs.Level) -> list[str]:
    """Requested model first, then the fallback; the writer is dropped over budget."""
    settings = get_settings()
    if level is costs.Level.DEFAULT_MODEL_ONLY:
        return [settings.llm_model_default]
    models = [settings.llm_model_default, settings.llm_model_writer]
    return models[::-1] if writer else models


def _is_transient(error: anthropic.APIError) -> bool:
    if isinstance(error, anthropic.APIStatusError):
        return error.status_code == 429 or error.status_code >= 500
    return isinstance(error, anthropic.APIConnectionError)


async def _create(
    model: str, system: str, messages: list[MessageParam], max_tokens: int
) -> Message:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise LlmUnavailable
    return await get_client(settings.anthropic_api_key).messages.create(
        model=model,
        max_tokens=max_tokens,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=messages,
        output_config={"effort": "medium" if model == settings.llm_model_writer else "low"},
    )


async def _journal(
    tenant_id: UUID, agent: str, purpose: str, model: str, response: Message, latency_ms: int
) -> None:
    usage = costs.Usage(
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cache_write_tokens=response.usage.cache_creation_input_tokens or 0,
        cache_read_tokens=response.usage.cache_read_input_tokens or 0,
    )
    cost = costs.cost_usd(model, usage)
    async with tenant_session(tenant_id) as db:
        db.add(
            LlmCall(
                tenant_id=tenant_id,
                purpose=purpose,
                model=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_write_tokens=usage.cache_write_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cost_usd=cost,
                latency_ms=latency_ms,
                request_id=response._request_id,
            )
        )
        alert = await costs.add_usage(db, tenant_id, agent, model, cost)
        if alert:
            events.record(db, tenant_id, "budget.alert", "tenant", tenant_id)
    if alert:
        await enqueue("notify_budget_alert_task", tenant_id)


async def complete(
    tenant_id: UUID,
    *,
    agent: str,
    purpose: str,
    system: str,
    messages: list[MessageParam],
    writer: bool = False,
    max_tokens: int = 4000,
) -> str:
    """Return the text of one reply. `system` must be frozen to benefit from the cache."""
    level = await costs.budget_level(tenant_id)
    if level is costs.Level.BLOCKED:
        raise BudgetExceeded
    for model in _models(writer, level):
        # Checked before the call: an unpriced model could not be counted in the budget.
        if model not in costs.PRICES:
            raise RuntimeError(f"no price known for model {model}")
        started = time.monotonic()
        try:
            response = await _create(model, system, messages, max_tokens)
        except anthropic.APIError as error:
            if not _is_transient(error):
                raise
            logger.warning("model %s unavailable: %s", model, type(error).__name__)
            continue
        latency_ms = int((time.monotonic() - started) * 1000)
        await _journal(tenant_id, agent, purpose, model, response, latency_ms)
        if response.stop_reason == "refusal":
            raise LlmRefused
        return "".join(block.text for block in response.content if block.type == "text")
    raise LlmUnavailable
