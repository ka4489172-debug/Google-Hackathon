"""LangGraph wiring for the 6-agent corridor.

START -> triage -> {dispatch | post_incident}
dispatch -> conflict || signal  (parallel)
{conflict, signal} -> notify
notify -> monitor -> {conflict || signal (loop) | post_incident}
post_incident -> END
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from greenwave.agents import conflict, dispatch, notify, post_incident, signal, triage
from greenwave.config import settings
from greenwave.monitor import monitor_node
from greenwave.state import GreenWaveState


def _after_triage(state: GreenWaveState) -> str:
    """Routine incidents skip the corridor and go straight to the report."""
    if state.get("severity") == "routine":
        return "post_incident"
    return "dispatch"


def _after_monitor(state: GreenWaveState):
    """Either re-dispatch (if rerouting), loop, or terminate."""
    if state.get("ambulance_arrived"):
        return "post_incident"
    if state.get("monitor_tick", 0) >= settings.max_monitor_iterations:
        return "post_incident"
    if state.get("needs_reroute"):
        # Re-run Dispatch from the ambulance's current position. Dispatch reads
        # `state.ambulance_position` (set each tick by Monitor) and uses it as
        # the origin when present, so re-dispatch automatically picks up the
        # current location.
        return "dispatch"
    return ["conflict", "signal"]


def build_graph():
    g: StateGraph = StateGraph(GreenWaveState)

    g.add_node("triage", triage.run)
    g.add_node("dispatch", dispatch.run)
    g.add_node("conflict", conflict.run)
    g.add_node("signal", signal.run)
    g.add_node("notify", notify.run)
    g.add_node("monitor", monitor_node)
    g.add_node("post_incident", post_incident.run)

    g.add_edge(START, "triage")
    g.add_conditional_edges(
        "triage",
        _after_triage,
        {"dispatch": "dispatch", "post_incident": "post_incident"},
    )

    # Parallel fan-out: dispatch -> (conflict, signal)
    g.add_edge("dispatch", "conflict")
    g.add_edge("dispatch", "signal")

    # Fan-in: both must complete before notify runs
    g.add_edge("conflict", "notify")
    g.add_edge("signal", "notify")

    g.add_edge("notify", "monitor")
    g.add_conditional_edges(
        "monitor",
        _after_monitor,
        ["conflict", "signal", "dispatch", "post_incident"],
    )

    g.add_edge("post_incident", END)

    return g.compile()


graph = build_graph()
