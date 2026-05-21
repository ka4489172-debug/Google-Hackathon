"""Dispatch Agent — predicts route via Google Maps + finds intersections."""

from __future__ import annotations

from pydantic import BaseModel

from greenwave.agents._base import run_with_trace
from greenwave.config import settings
from greenwave.simulation_runner import runner as sim
from greenwave.state import GreenWaveState, Intersection
from greenwave.tools.db import (
    query_lights_along_route,
    update_ambulance_position,
    update_incident_route,
)
from greenwave.tools.llm import call_llm
from greenwave.tools.maps import compute_route, total_polyline_length_m

SYSTEM_PROMPT = """You are the Dispatch Agent. You will be given a route summary
(polyline length, ETA, and an ordered list of traffic lights along it).
Produce a concise `justification` (1–2 sentences) explaining route quality and
intersection count. Do not invent intersections; use only the input.
"""


class DispatchOutput(BaseModel):
    intersections: list[Intersection]
    justification: str


async def run(state: GreenWaveState) -> dict:
    # On reroute, Monitor has updated `ambulance_position` to the live spot.
    # First dispatch uses the original origin.
    is_reroute = bool(state.get("needs_reroute"))
    origin = state["ambulance_position"] if is_reroute else state["origin"]
    dest = state["destination"]
    severity = state.get("severity", "urgent")

    async def _body():
        route = await compute_route(origin, dest, severity=severity)
        lights = await query_lights_along_route(route["route_geom_wkt"], buffer_m=30)

        # Per-light arc fraction → ETA (assume uniform speed for first pass; Monitor
        # recomputes this each tick using actual ambulance arc_length).
        total_m = total_polyline_length_m(route["polyline"]) or route["distance_m"]
        intersections: list[Intersection] = []
        for i, light in enumerate(lights):
            frac = float(light.get("arc_fraction") or 0)
            eta_to_light_s = int(route["eta_s"] * max(0.0, min(1.0, frac)))
            intersections.append(
                Intersection(
                    light_id=light["id"],
                    position=(light["lat"], light["lng"]),
                    eta_to_light_s=eta_to_light_s,
                    sequence=i + 1,
                )
            )

        summary_user = (
            f"Route distance: {route['distance_m']} m, "
            f"ETA: {route['eta_s']} s, "
            f"{len(intersections)} intersection(s) along path."
        )
        llm_out = await call_llm(
            system=SYSTEM_PROMPT,
            user=summary_user,
            response_model=DispatchOutput,
            tier="cheap",
        )
        # LLM proposes justification; we keep the real intersections.
        out = DispatchOutput(intersections=intersections, justification=llm_out.justification)

        # Persist the polyline + route geometry on the incident row.
        await update_incident_route(
            state["incident_id"],
            route["polyline"],
            route["route_geom_wkt"],
            route["eta_s"],
        )

        # Seed the ambulance row at origin and register with the sim runner so
        # it advances along the polyline during the monitor loop.
        ambulance_speed = settings.severity_speed_kph.get(severity, 45)
        await update_ambulance_position(
            state["incident_id"], origin[0], origin[1], 90, ambulance_speed, 0
        )
        sim.add(state["incident_id"], route["polyline"], severity)
        sim.start()

        patch = {
            "polyline": route["polyline"],
            "route_geom_wkt": route["route_geom_wkt"],
            "eta_s": route["eta_s"],
            "distance_m": route["distance_m"],
            "intersections": intersections,
            "dispatch_justification": out.justification,
            "ambulance_position": origin,
            "ambulance_heading_deg": 90,
            "ambulance_speed_kph": ambulance_speed,
            "ambulance_arrived": False,
            # On reroute, keep the tick counter ticking; first dispatch resets to 0.
            **({} if is_reroute else {"monitor_tick": 0}),
            # Clear the reroute signal so Monitor doesn't loop infinitely.
            "needs_reroute": False,
            "reroute_reason": "",
        }
        return patch, out.model_dump(mode="json"), out.justification

    return await run_with_trace(
        state, "dispatch",
        {"origin": list(origin), "destination": list(dest), "severity": severity},
        _body,
    )
