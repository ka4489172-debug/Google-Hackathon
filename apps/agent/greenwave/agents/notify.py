"""Driver Notify Agent — converts conflicts into per-driver text messages."""

from __future__ import annotations

from pydantic import BaseModel

from greenwave.agents._base import run_with_trace
from greenwave.state import GreenWaveState, Notification
from greenwave.tools.db import write_notification
from greenwave.tools.llm import call_llm

SYSTEM_PROMPT = """You are the Driver Notify Agent. Convert each DriverConflict
into a short, command-style notification in BOTH English and Urdu.

Rules:
- Verb-first ("Move right" not "Please move right"). Drivers act faster on
  commands.
- Round distance: nearest 50m below 500m; nearest 100m above.
- Always include WHY ("Ambulance approaching" / "Ambulance crossing").
- Urdu uses common spoken vocabulary, not literary forms.
- Keep each message under 15 words.

Map actions to phrasing:
  move_right    → "Move right in {d} meters. Ambulance approaching."
  move_left     → "Move left in {d} meters. Ambulance approaching."
  stop          → "Stop. Ambulance crossing."
  hold_at_green → "Hold at green light. Ambulance turning."
  clear_lane    → "Clear the lane. Ambulance behind you."
"""


class NotifyOutput(BaseModel):
    notifications: list[Notification]


async def run(state: GreenWaveState) -> dict:
    conflicts = state.get("conflicts", [])

    async def _body():
        if not conflicts:
            out = NotifyOutput(notifications=[])
            return ({"notifications_sent": 0}, out.model_dump(mode="json"), "No conflicts to notify.")

        # Pass conflicts as compact JSON — the LLM produces matching notifications.
        conflict_lines = "\n".join(
            f"- driver_id={c.driver_id} action={c.action} distance={c.distance_to_ambulance_m}m "
            f"ttc={c.time_to_conflict_s}s severity={c.severity}"
            for c in conflicts
        )
        user = (
            "Generate notifications for these driver conflicts:\n"
            f"{conflict_lines}\n\n"
            "Produce one `Notification` per conflict in the same order."
        )

        out = await call_llm(
            system=SYSTEM_PROMPT, user=user,
            response_model=NotifyOutput, tier="cheap",
        )

        # Persist — UNIQUE (incident_id, driver_id, monitor_tick) gives dedupe.
        sent = 0
        for n in out.notifications:
            inserted = await write_notification(
                state["incident_id"], str(n.driver_id),
                state.get("monitor_tick", 0),
                n.action, n.severity,
                n.distance_m, n.time_to_conflict_s,
                n.message_en, n.message_ur, n.justification,
            )
            if inserted:
                sent += 1

        return (
            {"notifications_sent": sent},
            out.model_dump(mode="json"),
            f"Sent {sent}/{len(out.notifications)} notifications (rest deduped).",
        )

    return await run_with_trace(
        state, "notify",
        {"conflict_count": len(conflicts)},
        _body,
    )
