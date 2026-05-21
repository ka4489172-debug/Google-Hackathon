"""Conflict Agent — finds drivers in the corridor + decides their action."""

from __future__ import annotations

from pydantic import BaseModel

from greenwave.agents._base import run_with_trace
from greenwave.config import settings
from greenwave.state import DriverConflict, GreenWaveState
from greenwave.tools.db import query_drivers_near_polyline
from greenwave.tools.llm import call_llm

SYSTEM_PROMPT = """You are the Conflict Agent. You'll receive an ambulance's
position + heading and a list of nearby drivers (id, position, heading).

For each driver, decide:
  - whether they are in conflict with the corridor
  - the action they should take: move_right | move_left | stop | hold_at_green | clear_lane
  - urgency (info | warning | urgent)
  - time_to_conflict_s estimate

Conflict rule:
  A driver is in conflict if they are within 200m of the polyline AND their
  heading is within ±45° of the ambulance's heading at that point, OR they are
  within 30m of an upcoming intersection regardless of heading.

You MUST include a `justification` per driver citing the specific facts
(headings, distance, why this action vs. alternatives).
"""


class ConflictOutput(BaseModel):
    conflicts: list[DriverConflict]
    summary: str


async def run(state: GreenWaveState) -> dict:
    route_wkt = state.get("route_geom_wkt", "")
    ambulance_pos = state.get("ambulance_position", state.get("origin", (0.0, 0.0)))
    heading = state.get("ambulance_heading_deg", 90)

    async def _body():
        drivers = await query_drivers_near_polyline(
            route_wkt,
            settings.corridor_width_m,
            exclude_acked_for_incident=state["incident_id"],
        )

        if not drivers:
            out = ConflictOutput(conflicts=[], summary="No drivers in corridor.")
            return ({"conflicts": []}, out.model_dump(mode="json"), out.summary)

        # Build a compact text view for the LLM.
        driver_lines = "\n".join(
            f"- {d['id']}: pos=({d['lat']:.5f},{d['lng']:.5f}) "
            f"heading={d['heading_deg']}° lang={d['language']}"
            for d in drivers
        )
        user = (
            f"Ambulance position: {ambulance_pos}\n"
            f"Ambulance heading: {heading}°\n"
            f"Nearby drivers (within {settings.corridor_width_m}m of route):\n{driver_lines}\n"
            f"\nReturn a `DriverConflict` for every driver above OR explain why each is not in conflict."
        )

        out = await call_llm(
            system=SYSTEM_PROMPT, user=user,
            response_model=ConflictOutput, tier="cheap",
        )

        # State patch: replace this tick's conflicts. The reducer on the field
        # appends, so callers should reset between ticks if accumulation is
        # undesired. For now we accumulate — Notify dedupes downstream.
        return ({"conflicts": out.conflicts}, out.model_dump(mode="json"), out.summary)

    return await run_with_trace(
        state, "conflict",
        {"driver_count": "?", "ambulance_position": list(ambulance_pos)},
        _body,
    )
