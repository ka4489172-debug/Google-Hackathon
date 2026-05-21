"""Triage Agent — severity classification."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from greenwave.agents._base import run_with_trace
from greenwave.state import GreenWaveState
from greenwave.tools.db import init_pool
from greenwave.tools.llm import call_llm

SYSTEM_PROMPT = """You are the Triage Agent for an ambulance corridor system.
Classify incident severity into exactly one of: critical | urgent | routine.

Decision rubric:
- critical: cardiac arrest, severe trauma, active hemorrhage, unconscious,
            child <2yr respiratory distress. Activate full corridor.
- urgent:   stable but time-sensitive (stroke window, labor, severe pain).
            Activate partial corridor.
- routine:  stable transport, non-life-threatening. No corridor.

Aggression value: critical=1.0, urgent=0.6, routine=0.0.

You MUST include a `justification` (1–2 sentences) citing the specific cues
from the input that drove the decision.
"""


class TriageOutput(BaseModel):
    severity: Literal["critical", "urgent", "routine"]
    aggression: float = Field(ge=0.0, le=1.0)
    justification: str


async def run(state: GreenWaveState) -> dict:
    patient = state.get("patient_condition", "unknown")
    caller = state.get("caller_description", "none")
    user_prompt = (
        f"Patient condition: {patient}\n"
        f"Caller description: {caller}"
    )

    async def _body():
        out = await call_llm(
            system=SYSTEM_PROMPT,
            user=user_prompt,
            response_model=TriageOutput,
            tier="cheap",
        )
        # Persist severity + aggression on the incident row so the dispatcher
        # UI (which reads from incidents) can show the severity pill.
        pool = await init_pool()
        if pool is not None:
            async with pool.acquire() as conn:
                await conn.execute(
                    """UPDATE incidents
                         SET severity = $2::severity_t, aggression = $3
                       WHERE id = $1""",
                    state["incident_id"], out.severity, out.aggression,
                )
        patch = {
            "severity": out.severity,
            "aggression": out.aggression,
            "triage_justification": out.justification,
        }
        return patch, out.model_dump(mode="json"), out.justification

    return await run_with_trace(
        state, "triage", {"patient_condition": patient, "caller": caller}, _body
    )
