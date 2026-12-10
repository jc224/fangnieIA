"""Typed tools and the bounded agent loop. The model only touches data through tools."""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from anthropic import transform_schema
from anthropic.types import MessageParam, ToolParam, ToolUseBlock
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, update

from app.core import events, llm
from app.core.errors import AgentHandoff
from app.db import tenant_session
from app.models import AgentRun, ToolCall

MAX_TOOL_CALLS = 8


class ToolRejected(Exception):
    """The arguments break a business rule; the message is sent back to the model."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    risk: Literal["read", "write", "sensitive"]
    run: Callable[[Any], Awaitable[dict[str, Any]]]

    def definition(self) -> ToolParam:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": transform_schema(self.args),
            "strict": True,
        }


async def _start_run(tenant_id: UUID, agent: str, trigger: str) -> UUID:
    async with tenant_session(tenant_id) as db:
        run = AgentRun(tenant_id=tenant_id, agent=agent, trigger=trigger, status="running")
        db.add(run)
        await db.flush()
    return run.id


async def _end_run(tenant_id: UUID, run_id: UUID, status: str, calls: int) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(status=status, tool_calls_count=calls, ended_at=func.now())
        )
        if status == "handed_off":
            events.record(db, tenant_id, "agent.handed_off", "agent_run", run_id)


async def _call_tool(tenant_id: UUID, run_id: UUID, tool: Tool, block: ToolUseBlock) -> str | None:
    """Run the tool, journal the call and return why it was rejected, if it was."""
    started = time.monotonic()
    result, error = None, None
    try:
        result = await tool.run(tool.args.model_validate(block.input))
    except (ValidationError, ToolRejected) as failure:
        error = str(failure)
    async with tenant_session(tenant_id) as db:
        db.add(
            ToolCall(
                tenant_id=tenant_id,
                agent_run_id=run_id,
                name=tool.name,
                args=block.input,
                result=result,
                risk=tool.risk,
                duration_ms=int((time.monotonic() - started) * 1000),
                error=error,
            )
        )
    return error


def _rejection(block: ToolUseBlock, error: str) -> MessageParam:
    return {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": block.id, "content": error, "is_error": True}
        ],
    }


async def _loop(
    tenant_id: UUID, run_id: UUID, tool: Tool, prompt: str, options: dict[str, Any]
) -> tuple[bool, int]:
    """The task is over as soon as the tool succeeds: no further call is paid for."""
    messages: list[MessageParam] = [{"role": "user", "content": prompt}]
    for calls in range(1, MAX_TOOL_CALLS + 1):
        response = await llm.create_message(
            tenant_id,
            messages=messages,
            tools=[tool.definition()],
            agent_run_id=run_id,
            **options,
        )
        blocks = [b for b in response.content if b.type == "tool_use" and b.name == tool.name]
        # A truncated reply may carry incomplete arguments.
        if not blocks or response.stop_reason == "max_tokens":
            return False, calls - 1
        error = await _call_tool(tenant_id, run_id, tool, blocks[0])
        if error is None:
            return True, calls
        messages.append({"role": "assistant", "content": response.content})
        messages.append(_rejection(blocks[0], error))
    return False, MAX_TOOL_CALLS


async def run_agent(
    tenant_id: UUID,
    *,
    agent: str,
    trigger: str,
    system: str,
    prompt: str,
    tool: Tool,
    writer: bool = False,
    max_tokens: int = 4000,
) -> None:
    """Run until the tool succeeds, otherwise hand the task over to a human."""
    run_id = await _start_run(tenant_id, agent, trigger)
    options = {
        "agent": agent,
        "purpose": trigger,
        "system": system,
        "writer": writer,
        "max_tokens": max_tokens,
    }
    status, calls = "failed", 0
    try:
        done, calls = await _loop(tenant_id, run_id, tool, prompt, options)
        status = "done" if done else "handed_off"
    finally:
        await _end_run(tenant_id, run_id, status, calls)
    if status == "handed_off":
        raise AgentHandoff
