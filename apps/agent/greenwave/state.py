"""LangGraph state + the Pydantic models every agent reads/writes.

A LatLng is `(lat, lng)`. Polylines are lists of LatLng.

Conflict and Signal run in parallel, but they write to DIFFERENT state fields
(`conflicts` vs `light_holds`), so no reducer is needed — plain assignment
works. This also lets Monitor cleanly reset both lists at tick boundaries.
"""

from __future__ import annotations

from typing import Literal, TypedDict
from uuid import UUID

from pydantic import BaseModel

LatLng = tuple[float, float]

Severity = Literal["critical", "urgent", "routine"]
NotifyAction = Literal["move_right", "move_left", "stop", "hold_at_green", "clear_lane"]
NotifySeverity = Literal["info", "warning", "urgent"]


# ============================================================
# Per-agent output models (also used in LangGraph state)
# ============================================================
class Intersection(BaseModel):
    light_id: UUID
    position: LatLng
    eta_to_light_s: int
    sequence: int


class DriverConflict(BaseModel):
    driver_id: UUID
    distance_to_ambulance_m: int
    time_to_conflict_s: int
    action: NotifyAction
    severity: NotifySeverity
    justification: str


class LightHold(BaseModel):
    light_id: UUID
    hold_duration_s: int
    natural_green_at_arrival: bool
    cross_traffic_delay_s: int
    time_saved_s: int
    trade_off_justification: str


class Notification(BaseModel):
    driver_id: UUID
    action: NotifyAction
    severity: NotifySeverity
    distance_m: int
    time_to_conflict_s: int
    message_en: str
    message_ur: str
    justification: str = ""


# ============================================================
# Graph state
# ============================================================
class GreenWaveState(TypedDict, total=False):
    # identifiers
    incident_id: str
    monitor_tick: int

    # raw input (carried so other nodes can use it)
    patient_condition: str
    caller_description: str
    origin: LatLng
    destination: LatLng

    # Triage output
    severity: Severity
    aggression: float
    triage_justification: str

    # Dispatch output
    polyline: list[LatLng]
    route_geom_wkt: str
    eta_s: int
    distance_m: int
    intersections: list[Intersection]
    dispatch_justification: str

    # Live state (updated by Monitor)
    ambulance_position: LatLng
    ambulance_heading_deg: int
    ambulance_speed_kph: int
    ambulance_arrived: bool

    # Parallel branches write these (different fields, no reducer needed).
    # Monitor resets both to [] at each tick boundary.
    conflicts: list[DriverConflict]
    light_holds: list[LightHold]

    # Notify output
    notifications_sent: int

    # PostIncident output
    eta_baseline_no_corridor_s: int
    actual_arrival_s: int
    time_saved_s: int

    # Reroute signal (set by Monitor, consumed by graph routing)
    needs_reroute: bool
    reroute_reason: str

    # Error envelope (set by any node on hard failure)
    error: str | None
