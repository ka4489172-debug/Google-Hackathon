"""Supabase / Postgres access. Uses asyncpg directly against SUPABASE_DB_URL."""

from __future__ import annotations

import json
from typing import Any

import asyncpg
import structlog

from greenwave.config import settings

log = structlog.get_logger()

_pool: asyncpg.Pool | None = None


async def init_pool() -> asyncpg.Pool | None:
    global _pool
    if _pool is not None:
        return _pool
    if not settings.supabase_db_url:
        log.warning("db.no_url_configured", message="SUPABASE_DB_URL not set; DB calls will no-op")
        return None
    _pool = await asyncpg.create_pool(
        settings.supabase_db_url,
        min_size=1,
        max_size=10,
        command_timeout=10,
    )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


# ============================================================
# LLM cache
# ============================================================
async def get_llm_cache(key: str) -> dict[str, Any] | None:
    pool = await init_pool()
    if pool is None:
        return None
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT response_json FROM llm_cache WHERE cache_key = $1", key
        )
        if not row:
            return None
        val = row["response_json"]
        return json.loads(val) if isinstance(val, str) else val


async def set_llm_cache(key: str, model_name: str, response: dict[str, Any]) -> None:
    pool = await init_pool()
    if pool is None:
        return
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO llm_cache (cache_key, model, response_json)
               VALUES ($1, $2, $3::jsonb)
               ON CONFLICT (cache_key) DO NOTHING""",
            key,
            model_name,
            json.dumps(response),
        )


# ============================================================
# Routes cache
# ============================================================
async def get_route_cache(key: str) -> dict[str, Any] | None:
    pool = await init_pool()
    if pool is None:
        return None
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT polyline, eta_s, distance_m, ST_AsText(route_geom::geometry) AS wkt "
            "FROM routes_cache WHERE cache_key = $1",
            key,
        )
        if not row:
            return None
        poly = row["polyline"]
        poly = json.loads(poly) if isinstance(poly, str) else poly
        return {
            "polyline": [tuple(p) for p in poly],
            "eta_s": row["eta_s"],
            "distance_m": row["distance_m"],
            "route_geom_wkt": row["wkt"],
        }


async def set_route_cache(
    key: str,
    origin: tuple[float, float],
    dest: tuple[float, float],
    hour: int,
    result: dict[str, Any],
) -> None:
    pool = await init_pool()
    if pool is None:
        return
    wkt = result.get("route_geom_wkt") or (
        "LINESTRING(" + ", ".join(f"{lng} {lat}" for lat, lng in result["polyline"]) + ")"
    )
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO routes_cache
                 (cache_key, origin_lat, origin_lng, dest_lat, dest_lng,
                  hour_bucket, polyline, eta_s, distance_m, route_geom)
               VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8, $9, ST_GeogFromText($10))
               ON CONFLICT (cache_key) DO NOTHING""",
            key,
            origin[0], origin[1], dest[0], dest[1],
            hour,
            json.dumps(result["polyline"]),
            result["eta_s"],
            result["distance_m"],
            wkt,
        )


# ============================================================
# Agent traces / runs
# ============================================================
async def write_trace(
    incident_id: str,
    agent_name: str,
    monitor_tick: int,
    input_data: dict[str, Any],
    output_data: dict[str, Any] | None,
    reasoning: str | None,
    latency_ms: int | None = None,
    success: bool = True,
    error: str | None = None,
) -> None:
    pool = await init_pool()
    if pool is None:
        return
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO agent_traces
                 (incident_id, agent_name, monitor_tick, input_json, output_json,
                  reasoning, latency_ms, success, error)
               VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6, $7, $8, $9)""",
            incident_id,
            agent_name,
            monitor_tick,
            json.dumps(input_data),
            json.dumps(output_data) if output_data is not None else None,
            reasoning,
            latency_ms,
            success,
            error,
        )


async def claim_agent_run(incident_id: str, agent_name: str, monitor_tick: int) -> bool:
    """Idempotency check. Returns True if this is the first call for the triple."""
    pool = await init_pool()
    if pool is None:
        return True  # No DB → don't block in dev.
    async with pool.acquire() as conn:
        try:
            await conn.execute(
                """INSERT INTO agent_runs (incident_id, agent_name, monitor_tick, status)
                   VALUES ($1, $2, $3, 'pending')""",
                incident_id, agent_name, monitor_tick,
            )
            return True
        except asyncpg.UniqueViolationError:
            return False


async def finalize_agent_run(
    incident_id: str,
    agent_name: str,
    monitor_tick: int,
    status: str,
    error: str | None = None,
) -> None:
    pool = await init_pool()
    if pool is None:
        return
    async with pool.acquire() as conn:
        await conn.execute(
            """UPDATE agent_runs
                 SET status = $4, error = $5, finished_at = NOW()
               WHERE incident_id = $1 AND agent_name = $2 AND monitor_tick = $3""",
            incident_id, agent_name, monitor_tick, status, error,
        )


# ============================================================
# Geo queries
# ============================================================
async def query_drivers_near_polyline(
    polyline_wkt: str,
    corridor_m: int = 200,
    *,
    exclude_acked_for_incident: str | None = None,
    ack_window_seconds: int = 30,
) -> list[dict[str, Any]]:
    """Drivers within `corridor_m` of the route.

    If `exclude_acked_for_incident` is given, drivers who acknowledged a
    notification for that incident within `ack_window_seconds` are excluded —
    Conflict Agent uses this so it doesn't re-notify a driver who just moved.
    """
    pool = await init_pool()
    if pool is None:
        return []
    async with pool.acquire() as conn:
        if exclude_acked_for_incident:
            rows = await conn.fetch(
                """SELECT d.id, d.label,
                          ST_Y(d.position::geometry) AS lat,
                          ST_X(d.position::geometry) AS lng,
                          d.heading_deg, d.speed_kph, d.language::text AS language
                   FROM drivers d
                   WHERE ST_DWithin(d.position, ST_GeogFromText($1), $2)
                     AND NOT EXISTS (
                       SELECT 1 FROM notifications n
                       WHERE n.driver_id = d.id
                         AND n.incident_id = $3
                         AND n.acknowledged_at IS NOT NULL
                         AND n.acknowledged_at > NOW() - make_interval(secs => $4)
                     )""",
                polyline_wkt, corridor_m, exclude_acked_for_incident, ack_window_seconds,
            )
        else:
            rows = await conn.fetch(
                """SELECT id, label,
                          ST_Y(position::geometry) AS lat,
                          ST_X(position::geometry) AS lng,
                          heading_deg, speed_kph, language::text AS language
                   FROM drivers
                   WHERE ST_DWithin(position, ST_GeogFromText($1), $2)""",
                polyline_wkt, corridor_m,
            )
        return [dict(r) for r in rows]


async def distance_to_route_m(incident_id: str) -> int | None:
    """Perpendicular distance (m) from current ambulance position to the route line.

    Returns None if no ambulance row or no route_geom yet.
    """
    pool = await init_pool()
    if pool is None:
        return None
    async with pool.acquire() as conn:
        return await conn.fetchval(
            """SELECT ST_Distance(a.position, i.route_geom)::int
               FROM ambulances a
               JOIN incidents i ON a.incident_id = i.id
               WHERE a.incident_id = $1
                 AND i.route_geom IS NOT NULL""",
            incident_id,
        )


async def query_lights_along_route(
    route_geom_wkt: str, buffer_m: int = 30
) -> list[dict[str, Any]]:
    pool = await init_pool()
    if pool is None:
        return []
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, label,
                      ST_Y(position::geometry) AS lat,
                      ST_X(position::geometry) AS lng,
                      state::text AS state, default_cycle_s,
                      ST_LineLocatePoint(
                        ST_GeomFromText($1, 4326),
                        position::geometry
                      ) AS arc_fraction
               FROM lights
               WHERE ST_DWithin(position, ST_GeogFromText($1), $2)
               ORDER BY arc_fraction""",
            route_geom_wkt, buffer_m,
        )
        return [dict(r) for r in rows]


# ============================================================
# Writers used by Notify / Signal / Monitor
# ============================================================
async def write_notification(
    incident_id: str,
    driver_id: str,
    monitor_tick: int,
    action: str,
    severity: str,
    distance_m: int,
    time_to_conflict_s: int,
    message_en: str,
    message_ur: str,
    justification: str | None,
    dedupe_window_seconds: int = 30,
) -> bool:
    """Insert a notification with cross-tick dedupe.

    Returns False (and skips the insert) if there's already an unacknowledged
    notification for the same (incident, driver, action) within
    `dedupe_window_seconds`. This is what stops the Monitor loop from
    re-notifying the same driver every tick when their conflict persists.
    """
    pool = await init_pool()
    if pool is None:
        return True
    async with pool.acquire() as conn:
        recent = await conn.fetchval(
            """SELECT 1 FROM notifications
               WHERE incident_id = $1
                 AND driver_id   = $2
                 AND action      = $3::notify_action_t
                 AND acknowledged_at IS NULL
                 AND created_at  > NOW() - make_interval(secs => $4)
               LIMIT 1""",
            incident_id, driver_id, action, dedupe_window_seconds,
        )
        if recent:
            return False
        try:
            await conn.execute(
                """INSERT INTO notifications
                     (incident_id, driver_id, monitor_tick, action, severity,
                      distance_m, time_to_conflict_s, message_en, message_ur, justification)
                   VALUES ($1, $2, $3, $4::notify_action_t, $5::notify_severity_t,
                           $6, $7, $8, $9, $10)""",
                incident_id, driver_id, monitor_tick, action, severity,
                distance_m, time_to_conflict_s, message_en, message_ur, justification,
            )
            return True
        except asyncpg.UniqueViolationError:
            return False


async def write_light_hold(
    incident_id: str,
    light_id: str,
    monitor_tick: int,
    hold_duration_s: int,
    cross_traffic_delay_s: int,
    time_saved_s: int,
    natural_green_at_arrival: bool,
    justification: str | None,
) -> None:
    pool = await init_pool()
    if pool is None:
        return
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO light_holds
                 (incident_id, light_id, monitor_tick, hold_duration_s,
                  cross_traffic_delay_s, time_saved_s,
                  natural_green_at_arrival, justification)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
               ON CONFLICT (incident_id, light_id, monitor_tick) DO NOTHING""",
            incident_id, light_id, monitor_tick, hold_duration_s,
            cross_traffic_delay_s, time_saved_s,
            natural_green_at_arrival, justification,
        )
        if hold_duration_s > 0:
            await conn.execute(
                """UPDATE lights
                     SET state = 'held',
                         held_until = NOW() + make_interval(secs => $1)
                   WHERE id = $2""",
                hold_duration_s, light_id,
            )


async def update_ambulance_position(
    incident_id: str,
    lat: float,
    lng: float,
    heading_deg: int,
    speed_kph: int,
    arc_length_m: int,
) -> None:
    pool = await init_pool()
    if pool is None:
        return
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO ambulances (incident_id, position, heading_deg, speed_kph, arc_length_m)
               VALUES ($1, ST_GeogFromText($2), $3, $4, $5)
               ON CONFLICT (incident_id) DO UPDATE
                 SET position = EXCLUDED.position,
                     heading_deg = EXCLUDED.heading_deg,
                     speed_kph = EXCLUDED.speed_kph,
                     arc_length_m = EXCLUDED.arc_length_m,
                     updated_at = NOW()""",
            incident_id,
            f"POINT({lng} {lat})",
            heading_deg, speed_kph, arc_length_m,
        )


async def get_ambulance_position(incident_id: str) -> dict[str, Any] | None:
    """Latest ambulance position for an incident. Returns None if no row yet."""
    pool = await init_pool()
    if pool is None:
        return None
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """SELECT ST_Y(position::geometry) AS lat,
                      ST_X(position::geometry) AS lng,
                      heading_deg, speed_kph, arc_length_m
               FROM ambulances WHERE incident_id = $1""",
            incident_id,
        )
        return dict(row) if row else None


async def update_incident_route(
    incident_id: str,
    route_polyline: list[tuple[float, float]],
    route_geom_wkt: str,
    eta_initial_s: int,
) -> None:
    """Persist Dispatch's output to the incidents row + mark in_transit."""
    pool = await init_pool()
    if pool is None:
        return
    import json as _json
    async with pool.acquire() as conn:
        await conn.execute(
            """UPDATE incidents
                 SET status = 'in_transit',
                     route_polyline = $2::jsonb,
                     route_geom = ST_GeogFromText($3),
                     eta_initial_s = $4
               WHERE id = $1""",
            incident_id,
            _json.dumps(route_polyline),
            route_geom_wkt,
            eta_initial_s,
        )


async def get_incident(incident_id: str) -> dict[str, Any] | None:
    pool = await init_pool()
    if pool is None:
        return None
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """SELECT id, patient_condition, caller_description,
                      ST_Y(origin::geometry) AS origin_lat,
                      ST_X(origin::geometry) AS origin_lng,
                      ST_Y(destination::geometry) AS dest_lat,
                      ST_X(destination::geometry) AS dest_lng,
                      severity, status
               FROM incidents WHERE id = $1""",
            incident_id,
        )
        return dict(row) if row else None


async def update_incident_status(incident_id: str, status: str, **fields: Any) -> None:
    pool = await init_pool()
    if pool is None:
        return
    set_clauses = ["status = $2::incident_status_t"]
    args: list[Any] = [incident_id, status]
    i = 3
    for k, v in fields.items():
        set_clauses.append(f"{k} = ${i}")
        args.append(v)
        i += 1
    async with pool.acquire() as conn:
        await conn.execute(
            f"UPDATE incidents SET {', '.join(set_clauses)} WHERE id = $1",
            *args,
        )
