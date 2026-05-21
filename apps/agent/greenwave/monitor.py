"""Monitor — non-LLM orchestration node + loop guard.

Each tick:
  1. Sleep `monitor_tick_seconds`.
  2. Pull live ambulance position from the DB (sim_runner writes it).
  3. Update state with new position.
  4. Check arrival, check reroute conditions, bump tick.
  5. Reset per-tick lists.
"""

from __future__ import annotations

import asyncio

import structlog

from greenwave.config import settings
from greenwave.state import GreenWaveState
from greenwave.tools.db import distance_to_route_m, get_ambulance_position
from greenwave.tools.maps import _haversine_m, total_polyline_length_m

log = structlog.get_logger()


async def monitor_node(state: GreenWaveState) -> dict:
    await asyncio.sleep(settings.monitor_tick_seconds)

    incident_id = state["incident_id"]
    tick = state.get("monitor_tick", 0) + 1
    dest = state.get("destination")

    live = await get_ambulance_position(incident_id)
    if live:
        pos = (live["lat"], live["lng"])
        heading = live.get("heading_deg") or state.get("ambulance_heading_deg", 90)
        speed = live.get("speed_kph") or state.get("ambulance_speed_kph", 0)
        arc_m = live.get("arc_length_m", 0) or 0
    else:
        pos = state.get("ambulance_position")
        heading = state.get("ambulance_heading_deg", 90)
        speed = state.get("ambulance_speed_kph", 0)
        arc_m = 0

    arrived = bool(pos and dest and _haversine_m(pos, dest) < 50)
    if arrived:
        log.info("monitor.arrived", incident=incident_id, tick=tick)

    needs_reroute, reroute_reason = await _check_reroute(state, arc_m, tick)
    if needs_reroute:
        log.warning(
            "monitor.reroute_needed",
            incident=incident_id, tick=tick, reason=reroute_reason,
        )

    return {
        "monitor_tick": tick,
        "ambulance_arrived": arrived,
        "ambulance_position": pos,
        "ambulance_heading_deg": heading,
        "ambulance_speed_kph": speed,
        "needs_reroute": needs_reroute,
        "reroute_reason": reroute_reason,
        # Reset per-tick lists so Conflict/Signal start fresh.
        "conflicts": [],
        "light_holds": [],
    }


async def _check_reroute(
    state: GreenWaveState, arc_m: int, tick: int
) -> tuple[bool, str]:
    """Return (needs_reroute, reason).

    Triggers:
      1. Off-polyline: ambulance is >reroute_offpath_m from the route line.
      2. ETA drift:    progress along route diverges from expected by >drift threshold.

    Mock-mode caveat: the simulation_runner is artificially boosted by
    `demo_speed_multiplier`, so actual_arc grows much faster than the mock
    ETA predicts. Skip the ETA drift trigger in mock mode — it's not
    meaningful when sim speed and ETA are decoupled. Off-polyline still fires.
    """
    incident_id = state["incident_id"]

    # 1) Off-polyline (uses PostGIS via the route_geom we persisted).
    off = await distance_to_route_m(incident_id)
    if off is not None and off > settings.reroute_offpath_m:
        return True, f"off_polyline:{off}m"

    # 2) ETA drift — only meaningful in live mode.
    if settings.is_mock:
        return False, ""

    polyline = state.get("polyline") or []
    eta_s = state.get("eta_s") or 0
    if polyline and eta_s and tick > 0:
        total_m = total_polyline_length_m(polyline)
        if total_m > 0:
            elapsed_s = tick * settings.monitor_tick_seconds
            expected_arc = total_m * (elapsed_s / max(1, eta_s))
            drift_ratio = abs(arc_m - expected_arc) / total_m
            if drift_ratio > settings.reroute_eta_drift:
                return (
                    True,
                    f"eta_drift:{drift_ratio:.2f} (actual={arc_m}m expected={int(expected_arc)}m)",
                )

    return False, ""
