"""Background ambulance simulator (mock mode).

For each active incident, interpolates the ambulance along its polyline at
the speed dictated by severity, and writes position updates to Supabase.
The mobile app sees the marker move via Realtime.

Live mode replaces this with a real driver telemetry stream.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from math import atan2, cos, degrees, radians, sin

import structlog

from greenwave.config import settings
from greenwave.tools.db import update_ambulance_position
from greenwave.tools.maps import _haversine_m

log = structlog.get_logger()


@dataclass
class ActiveIncident:
    incident_id: str
    polyline: list[tuple[float, float]]
    speed_kph: int
    arc_length_m: int = 0
    on_segment: int = 0
    arrived: bool = False
    # Cumulative arc length to each polyline vertex (computed once).
    cum_lengths_m: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        cum = [0]
        for i in range(len(self.polyline) - 1):
            cum.append(cum[-1] + _haversine_m(self.polyline[i], self.polyline[i + 1]))
        self.cum_lengths_m = cum


class SimulationRunner:
    def __init__(self) -> None:
        self._active: dict[str, ActiveIncident] = {}
        self._task: asyncio.Task | None = None

    def add(self, incident_id: str, polyline: list[tuple[float, float]], severity: str) -> None:
        speed = settings.severity_speed_kph.get(severity, 45)
        self._active[incident_id] = ActiveIncident(incident_id, polyline, speed)
        log.info("sim.added", incident=incident_id, speed_kph=speed)

    def remove(self, incident_id: str) -> None:
        self._active.pop(incident_id, None)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        target_tick_s = 1.0
        last = time.monotonic()
        while True:
            try:
                await asyncio.sleep(target_tick_s)
                now = time.monotonic()
                # Use ACTUAL elapsed time, not the target — if the event loop
                # was busy with agent work, dt_s > target_tick_s and we still
                # advance the ambulance the correct distance.
                dt_s = now - last
                last = now
                for inc in list(self._active.values()):
                    if inc.arrived:
                        continue
                    await self._advance(inc, dt_s)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # pragma: no cover
                log.exception("sim.error", error=str(e))

    async def _advance(self, inc: ActiveIncident, dt_s: float) -> None:
        effective_kph = inc.speed_kph * settings.demo_speed_multiplier
        step_m = int(effective_kph * 1000 / 3600 * dt_s)
        inc.arc_length_m += step_m
        total = inc.cum_lengths_m[-1] if inc.cum_lengths_m else 0
        if inc.arc_length_m >= total:
            inc.arrived = True
            inc.arc_length_m = total
            last = inc.polyline[-1]
            await update_ambulance_position(inc.incident_id, last[0], last[1], 0, 0, total)
            log.info("sim.arrived", incident=inc.incident_id)
            return

        # Find which segment we're on.
        while (
            inc.on_segment + 1 < len(inc.cum_lengths_m)
            and inc.cum_lengths_m[inc.on_segment + 1] < inc.arc_length_m
        ):
            inc.on_segment += 1

        seg_start = inc.polyline[inc.on_segment]
        seg_end = inc.polyline[min(inc.on_segment + 1, len(inc.polyline) - 1)]
        seg_len = inc.cum_lengths_m[inc.on_segment + 1] - inc.cum_lengths_m[inc.on_segment]
        seg_len = max(1, seg_len)
        seg_frac = (inc.arc_length_m - inc.cum_lengths_m[inc.on_segment]) / seg_len

        lat = seg_start[0] + (seg_end[0] - seg_start[0]) * seg_frac
        lng = seg_start[1] + (seg_end[1] - seg_start[1]) * seg_frac
        heading = _bearing(seg_start, seg_end)
        await update_ambulance_position(
            inc.incident_id, lat, lng, heading, inc.speed_kph, inc.arc_length_m
        )


def _bearing(a: tuple[float, float], b: tuple[float, float]) -> int:
    lat1, lng1 = map(radians, a)
    lat2, lng2 = map(radians, b)
    dlng = lng2 - lng1
    y = sin(dlng) * cos(lat2)
    x = cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(dlng)
    return int((degrees(atan2(y, x)) + 360) % 360)


runner = SimulationRunner()
