"""Post-Incident Agent — outcome report after the ambulance arrives."""

from __future__ import annotations

from pydantic import BaseModel

from greenwave.agents._base import run_with_trace
from greenwave.state import GreenWaveState
from greenwave.tools.db import update_incident_status
from greenwave.tools.llm import call_llm
from greenwave.tools.maps import compute_route

SYSTEM_PROMPT = """You are the Post-Incident Agent. Produce an outcome report
comparing the actual trip to a no-corridor baseline. Write a 2–3 sentence
`narrative` suitable for a dispatch supervisor — concrete numbers, no fluff.
"""


class PostIncidentOutput(BaseModel):
    eta_predicted_s: int
    eta_baseline_no_corridor_s: int
    actual_arrival_s: int
    time_saved_s: int
    narrative: str


async def run(state: GreenWaveState) -> dict:
    origin = state.get("origin", (0.0, 0.0))
    dest = state.get("destination", (0.0, 0.0))
    eta_predicted = state.get("eta_s", 0)
    actual = state.get("actual_arrival_s", eta_predicted)

    async def _body():
        # Counterfactual: route without corridor influence.
        baseline = await compute_route(origin, dest, severity="routine")
        baseline_eta = int(baseline["eta_s"] * 1.5)  # rough penalty for no preemption

        user = (
            f"Predicted ETA (with corridor): {eta_predicted}s\n"
            f"Baseline ETA (no corridor):    {baseline_eta}s\n"
            f"Actual arrival:                {actual}s\n"
            f"Lights held: {len(state.get('light_holds', []))}\n"
            f"Notifications sent: {state.get('notifications_sent', 0)}\n"
        )
        out = await call_llm(
            system=SYSTEM_PROMPT, user=user,
            response_model=PostIncidentOutput, tier="cheap",
        )

        await update_incident_status(
            state["incident_id"], "arrived",
            eta_final_s=actual,
            eta_baseline_no_corridor_s=baseline_eta,
        )

        return (
            {
                "eta_baseline_no_corridor_s": out.eta_baseline_no_corridor_s,
                "actual_arrival_s": out.actual_arrival_s,
                "time_saved_s": out.time_saved_s,
            },
            out.model_dump(mode="json"),
            out.narrative,
        )

    return await run_with_trace(
        state, "post_incident",
        {"eta_predicted_s": eta_predicted, "actual_arrival_s": actual},
        _body,
    )
