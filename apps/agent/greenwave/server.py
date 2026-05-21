"""FastAPI entrypoint.

Endpoints:
  GET  /health              — liveness
  POST /test/dispatch       — manually kick a graph run (dev convenience)
  POST /incidents/{id}/run  — run the graph for an existing incident

Background task: `pg_listener` listens on Postgres NOTIFY('incident_dispatch')
and kicks the graph automatically when a row is inserted.
"""

from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from typing import Any

import asyncpg
import structlog
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from greenwave.config import settings
from greenwave.graph import graph
from greenwave.simulation_runner import runner as sim
from greenwave.tools.db import close_pool, get_incident, init_pool

log = structlog.get_logger()

_listener_task: asyncio.Task | None = None


async def _run_graph_for_incident(incident_id: str) -> None:
    row = await get_incident(incident_id)
    if row is None:
        log.warning("graph.no_incident", incident=incident_id)
        return

    initial_state: dict[str, Any] = {
        "incident_id": incident_id,
        "patient_condition": row.get("patient_condition") or "",
        "caller_description": row.get("caller_description") or "",
        "origin": (row["origin_lat"], row["origin_lng"]),
        "destination": (row["dest_lat"], row["dest_lng"]),
        "monitor_tick": 0,
    }
    log.info("graph.start", incident=incident_id)
    try:
        final = await graph.ainvoke(initial_state)
        # Dispatch starts the simulator itself (see agents/dispatch.py).
        # When the graph terminates, deregister so it stops moving the marker.
        sim.remove(incident_id)
        log.info("graph.done", incident=incident_id, tick=final.get("monitor_tick"))
    except Exception as e:
        log.exception("graph.failed", incident=incident_id, error=str(e))
        sim.remove(incident_id)


async def _pg_listener() -> None:
    """LISTEN on incident_dispatch and invoke the graph."""
    if not settings.supabase_db_url:
        log.warning("listener.no_db_url")
        return
    while True:
        try:
            conn = await asyncpg.connect(settings.supabase_db_url)
            await conn.add_listener(
                "incident_dispatch",
                lambda _c, _p, _ch, payload: asyncio.create_task(
                    _run_graph_for_incident(payload)
                ),
            )
            log.info("listener.ready")
            # Park forever; the listener fires via callbacks.
            while True:
                await asyncio.sleep(3600)
        except Exception as e:
            log.exception("listener.reconnect", error=str(e))
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_pool()
    global _listener_task
    _listener_task = asyncio.create_task(_pg_listener())
    yield
    if _listener_task is not None:
        _listener_task.cancel()
    await sim.stop()
    await close_pool()


app = FastAPI(title="GreenWave Agent", lifespan=lifespan)


class HealthResponse(BaseModel):
    status: str
    mode: str
    db_configured: bool
    openai_configured: bool
    maps_configured: bool


@app.get("/health")
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        mode=settings.mode,
        db_configured=bool(settings.supabase_db_url),
        openai_configured=bool(settings.openai_api_key),
        maps_configured=bool(settings.google_maps_api_key),
    )


class TestDispatchRequest(BaseModel):
    patient_condition: str = "65yo male, chest pain, BP 80/50"
    origin: tuple[float, float] = (33.6712, 72.9985)
    destination: tuple[float, float] = (33.6612, 73.0683)


@app.post("/test/dispatch")
async def test_dispatch(req: TestDispatchRequest) -> dict[str, Any]:
    """Dev-only: create an incident row + run the graph synchronously.

    The pg_notify trigger will also fire and the listener will try to run the
    graph — that's fine, `claim_agent_run`'s PK gives idempotency.
    """
    incident_id = str(uuid.uuid4())
    pool = await init_pool()
    if pool is None:
        raise HTTPException(500, "SUPABASE_DB_URL not configured")
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO incidents
                 (id, patient_condition, caller_description, origin, destination, status)
               VALUES ($1, $2, $3, ST_GeogFromText($4), ST_GeogFromText($5), 'in_transit')""",
            incident_id,
            req.patient_condition,
            "manual /test/dispatch",
            f"POINT({req.origin[1]} {req.origin[0]})",
            f"POINT({req.destination[1]} {req.destination[0]})",
        )
    # Status='in_transit' so we don't trigger the pg_notify dispatcher.
    state: dict[str, Any] = {
        "incident_id": incident_id,
        "patient_condition": req.patient_condition,
        "caller_description": "manual /test/dispatch",
        "origin": req.origin,
        "destination": req.destination,
        "monitor_tick": 0,
    }
    final = await graph.ainvoke(state)
    return {
        "incident_id": incident_id,
        "severity": final.get("severity"),
        "eta_s": final.get("eta_s"),
        "monitor_tick": final.get("monitor_tick"),
        "ambulance_arrived": final.get("ambulance_arrived"),
        "notifications_sent": final.get("notifications_sent"),
        "error": final.get("error"),
    }


@app.post("/incidents/{incident_id}/run")
async def run_for_incident(incident_id: str) -> dict[str, str]:
    row = await get_incident(incident_id)
    if not row:
        raise HTTPException(404, "incident not found")
    asyncio.create_task(_run_graph_for_incident(incident_id))
    return {"status": "started", "incident_id": incident_id}
