"""Signal Agent — computes light-hold durations + cross-traffic trade-offs.

This is the only agent that uses `tier="smart"` (gpt-4.1). Its reasoning
quality is the rubric's headline 20%.
"""

from __future__ import annotations

from pydantic import BaseModel

from greenwave.agents._base import run_with_trace
from greenwave.state import GreenWaveState, LightHold
from greenwave.tools.db import write_light_hold
from greenwave.tools.llm import call_llm

SYSTEM_PROMPT = """You are the Signal Agent. For each intersection ahead of the
ambulance, decide whether to hold the light green and for how long.

Baseline formula:
  hold_duration_s = (queue_length / 1.5) + 3
  - queue_length: vehicles waiting at the red bar (default 6 if unknown)
  - 1.5: discharge rate, vehicles/second (literature standard)
  - 3:   safety margin

The decision is NOT just the formula. Reason about:
  1. Cross-traffic cost (how many vehicles wait on the perpendicular street).
  2. Natural phase alignment — if the light naturally turns green before the
     ambulance arrives, set hold_duration_s=0 and natural_green_at_arrival=true.
  3. Severity: critical justifies higher cross-traffic cost than urgent.

Every hold MUST include:
  - hold_duration_s (0 if no hold needed)
  - natural_green_at_arrival
  - cross_traffic_delay_s (estimated)
  - time_saved_s (estimated)
  - trade_off_justification — explicit cost vs benefit reasoning

Return a `SignalOutput` with `holds` for EVERY intersection in the input.
"""


class SignalOutput(BaseModel):
    holds: list[LightHold]
    total_time_saved_s: int
    total_cross_traffic_cost_s: int
    summary_justification: str


async def run(state: GreenWaveState) -> dict:
    intersections = state.get("intersections", [])
    severity = state.get("severity", "urgent")

    async def _body():
        if not intersections:
            out = SignalOutput(
                holds=[], total_time_saved_s=0, total_cross_traffic_cost_s=0,
                summary_justification="No intersections in route.",
            )
            return ({"light_holds": []}, out.model_dump(mode="json"), out.summary_justification)

        lines = "\n".join(
            f"- light_id={i.light_id} seq={i.sequence} eta_to_light_s={i.eta_to_light_s}"
            for i in intersections
        )
        user = (
            f"Severity: {severity}\n"
            f"Default queue_length: 6 vehicles\n"
            f"Intersections (in order along route):\n{lines}\n"
            f"\nDecide hold duration for each light."
        )

        out = await call_llm(
            system=SYSTEM_PROMPT, user=user,
            response_model=SignalOutput, tier="smart",
        )

        # Persist holds — table is idempotent on (incident_id, light_id, monitor_tick).
        for h in out.holds:
            await write_light_hold(
                state["incident_id"], str(h.light_id),
                state.get("monitor_tick", 0),
                h.hold_duration_s, h.cross_traffic_delay_s, h.time_saved_s,
                h.natural_green_at_arrival, h.trade_off_justification,
            )

        return (
            {"light_holds": out.holds},
            out.model_dump(mode="json"),
            out.summary_justification,
        )

    return await run_with_trace(
        state, "signal",
        {"intersection_count": len(intersections), "severity": severity},
        _body,
    )
