"""Deterministic mocks returned when GREENWAVE_MODE=mock.

Keep the shape identical to live output. If a live call returns a Pydantic
model, the mock must return the same model.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from greenwave.state import (
    DriverConflict,
    Intersection,
    LightHold,
    Notification,
)

# Stable UUIDs from the Islamabad seed
LIGHT_IDS = [
    UUID("11111111-1111-1111-1111-000000000001"),
    UUID("11111111-1111-1111-1111-000000000002"),
    UUID("11111111-1111-1111-1111-000000000003"),
    UUID("11111111-1111-1111-1111-000000000004"),
    UUID("11111111-1111-1111-1111-000000000005"),
    UUID("11111111-1111-1111-1111-000000000006"),
    UUID("11111111-1111-1111-1111-000000000007"),
]

DRIVER_IDS = [UUID(f"22222222-2222-2222-2222-{i:012d}") for i in range(1, 13)]


def mock_route_response() -> dict[str, Any]:
    """A canned Islamabad G-10 → Shifa polyline."""
    polyline = [
        (33.6712, 72.9985),
        (33.6730, 73.0145),
        (33.6700, 73.0285),
        (33.6680, 73.0420),
        (33.6655, 73.0540),
        (33.6630, 73.0610),
        (33.6612, 73.0683),
    ]
    return {
        "polyline": polyline,
        "eta_s": 720,
        "distance_m": 8400,
        "route_geom_wkt": "LINESTRING("
        + ", ".join(f"{lng} {lat}" for lat, lng in polyline)
        + ")",
    }


def mock_triage_output() -> dict[str, Any]:
    return {
        "severity": "critical",
        "aggression": 1.0,
        "justification": (
            "Mock: hypotension (80/50) + chest pain + diaphoresis in a 65yo male "
            "strongly suggests acute MI with cardiogenic shock."
        ),
    }


def mock_dispatch_output(polyline: list[tuple[float, float]], eta_s: int) -> dict[str, Any]:
    intersections = [
        Intersection(
            light_id=LIGHT_IDS[i],
            position=polyline[min(i, len(polyline) - 1)],
            eta_to_light_s=int(eta_s * (i + 1) / (len(LIGHT_IDS) + 1)),
            sequence=i + 1,
        )
        for i in range(len(LIGHT_IDS))
    ]
    return {
        "intersections": intersections,
        "justification": (
            "Mock: TRAFFIC_AWARE_OPTIMAL selected Jinnah Ave (8.4 km, 12 min). "
            "Avoids the 9th Ave construction zone."
        ),
    }


def mock_conflicts() -> list[DriverConflict]:
    return [
        DriverConflict(
            driver_id=DRIVER_IDS[6],
            distance_to_ambulance_m=180,
            time_to_conflict_s=12,
            action="move_right",
            severity="urgent",
            justification=(
                "Mock: driver D7 heading 92° (E); ambulance heading 88° (E). "
                "Same direction, 180m ahead. Right-shift opens the corridor."
            ),
        ),
        DriverConflict(
            driver_id=DRIVER_IDS[4],
            distance_to_ambulance_m=75,
            time_to_conflict_s=6,
            action="stop",
            severity="urgent",
            justification=(
                "Mock: driver D5 crossing N-S at L3; ambulance reaches L3 in 6s. "
                "Move-right insufficient; full stop is the only safe action."
            ),
        ),
    ]


def mock_light_holds() -> list[LightHold]:
    return [
        LightHold(
            light_id=LIGHT_IDS[0],
            hold_duration_s=0,
            natural_green_at_arrival=True,
            cross_traffic_delay_s=0,
            time_saved_s=0,
            trade_off_justification=(
                "Mock: L1 naturally turns green at t+88s; ambulance arrives at t+95s. "
                "No preemption needed."
            ),
        ),
        LightHold(
            light_id=LIGHT_IDS[2],
            hold_duration_s=7,
            natural_green_at_arrival=False,
            cross_traffic_delay_s=21,
            time_saved_s=28,
            trade_off_justification=(
                "Mock: hold green +7s (queue=6, discharge=1.5/s, margin=3s). "
                "Adds ~21s delay to 3 cross-traffic vehicles, saves 28s on the critical "
                "path. Severity=critical; ratio favors corridor."
            ),
        ),
    ]


def mock_notifications(conflicts: list[DriverConflict]) -> list[Notification]:
    en_phrases = {
        "move_right": "Move right in {d} meters. Ambulance approaching.",
        "move_left":  "Move left in {d} meters. Ambulance approaching.",
        "stop":       "Stop. Ambulance crossing.",
        "hold_at_green": "Hold at green light. Ambulance turning.",
        "clear_lane": "Clear the lane. Ambulance behind you.",
    }
    ur_phrases = {
        "move_right": "{d} meter baad dayein lane mein chalein. Ambulance aa rahi hai.",
        "move_left":  "{d} meter baad bayein lane mein chalein. Ambulance aa rahi hai.",
        "stop":       "Ruk jayein. Ambulance guzar rahi hai.",
        "hold_at_green": "Green light par ruk jayein. Ambulance mud rahi hai.",
        "clear_lane": "Lane khaali karein. Ambulance peeche hai.",
    }
    out = []
    for c in conflicts:
        d_rounded = round(c.distance_to_ambulance_m / 50) * 50 if c.distance_to_ambulance_m < 500 else round(c.distance_to_ambulance_m / 100) * 100
        out.append(
            Notification(
                driver_id=c.driver_id,
                action=c.action,
                severity=c.severity,
                distance_m=c.distance_to_ambulance_m,
                time_to_conflict_s=c.time_to_conflict_s,
                message_en=en_phrases[c.action].format(d=d_rounded),
                message_ur=ur_phrases[c.action].format(d=d_rounded),
                justification=c.justification,
            )
        )
    return out


def mock_post_incident_report(predicted_eta_s: int) -> dict[str, Any]:
    return {
        "eta_predicted_s": predicted_eta_s,
        "eta_baseline_no_corridor_s": int(predicted_eta_s * 1.5),
        "actual_arrival_s": predicted_eta_s + 25,
        "time_saved_s": int(predicted_eta_s * 0.5),
        "narrative": (
            "Mock: critical cardiac call from G-10 to Shifa completed in 12:25. "
            "Corridor saved an estimated 5:35 vs no-corridor baseline. 7 drivers "
            "notified; 2 of 5 lights held green for a combined 14s."
        ),
    }
