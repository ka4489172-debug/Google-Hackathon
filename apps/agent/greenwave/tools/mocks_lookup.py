"""Maps a response Pydantic model class to its mock instance.

Split out so `llm.py` doesn't import every agent's output models at module
load time (which would create import cycles).
"""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def mock_for_model(model_cls: type[T]) -> T:
    name = model_cls.__name__

    # Late imports to avoid cycles with the agents package.
    from greenwave.agents.conflict import ConflictOutput
    from greenwave.agents.dispatch import DispatchOutput
    from greenwave.agents.notify import NotifyOutput
    from greenwave.agents.post_incident import PostIncidentOutput
    from greenwave.agents.signal import SignalOutput
    from greenwave.agents.triage import TriageOutput
    from greenwave.tools import mocks

    if model_cls is TriageOutput:
        return TriageOutput(**mocks.mock_triage_output())  # type: ignore[return-value]
    if model_cls is DispatchOutput:
        route = mocks.mock_route_response()
        d = mocks.mock_dispatch_output(route["polyline"], route["eta_s"])
        return DispatchOutput(  # type: ignore[return-value]
            intersections=d["intersections"],
            justification=d["justification"],
        )
    if model_cls is ConflictOutput:
        return ConflictOutput(  # type: ignore[return-value]
            conflicts=mocks.mock_conflicts(),
            summary="Mock: 2 conflicts detected (1 lateral shift, 1 hard stop).",
        )
    if model_cls is SignalOutput:
        holds = mocks.mock_light_holds()
        return SignalOutput(  # type: ignore[return-value]
            holds=holds,
            total_time_saved_s=sum(h.time_saved_s for h in holds),
            total_cross_traffic_cost_s=sum(h.cross_traffic_delay_s for h in holds),
            summary_justification=(
                "Mock: 7 intersections analyzed; 1 requires preemption (L3, +7s). "
                "Net 28s saved at 21s cross-traffic cost."
            ),
        )
    if model_cls is NotifyOutput:
        return NotifyOutput(  # type: ignore[return-value]
            notifications=mocks.mock_notifications(mocks.mock_conflicts()),
        )
    if model_cls is PostIncidentOutput:
        return PostIncidentOutput(**mocks.mock_post_incident_report(720))  # type: ignore[return-value]

    raise ValueError(f"No mock registered for response model: {name}")
