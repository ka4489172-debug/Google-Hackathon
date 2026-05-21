"""Shared helpers for agent nodes — idempotency + trace + error envelope."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from greenwave.state import GreenWaveState
from greenwave.tools.db import (
    claim_agent_run,
    finalize_agent_run,
    write_trace,
)

log = structlog.get_logger()


async def run_with_trace(
    state: GreenWaveState,
    agent_name: str,
    input_data: dict[str, Any],
    runner: Callable[[], Awaitable[tuple[dict[str, Any], dict[str, Any], str]]],
) -> dict[str, Any]:
    """Wrap an agent's body with idempotency, timing, and trace-write.

    `runner` returns `(state_patch, output_for_trace, reasoning)`. Trace is
    written even on failure.
    """
    incident_id = state["incident_id"]
    tick = state.get("monitor_tick", 0)

    fresh = await claim_agent_run(incident_id, agent_name, tick)
    if not fresh:
        log.debug("agent.skip_duplicate", agent=agent_name, tick=tick)
        return {}

    started = time.monotonic()
    try:
        state_patch, output, reasoning = await runner()
        latency_ms = int((time.monotonic() - started) * 1000)
        await write_trace(
            incident_id, agent_name, tick, input_data, output, reasoning, latency_ms
        )
        await finalize_agent_run(incident_id, agent_name, tick, "success")
        log.info("agent.ok", agent=agent_name, tick=tick, latency_ms=latency_ms)
        return state_patch
    except Exception as e:  # pragma: no cover — runtime guard
        latency_ms = int((time.monotonic() - started) * 1000)
        await write_trace(
            incident_id, agent_name, tick, input_data,
            None, None, latency_ms, success=False, error=str(e),
        )
        await finalize_agent_run(incident_id, agent_name, tick, "failed", error=str(e))
        log.error("agent.failed", agent=agent_name, error=str(e))
        return {"error": f"{agent_name}: {e}"}
