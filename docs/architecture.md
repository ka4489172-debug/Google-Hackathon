# GreenWave architecture

System diagram, data model, and agent graph. Source of truth for design decisions — update when these change.

## Stack at a glance

| Layer | Pick |
|---|---|
| LLM | OpenAI `gpt-4o-mini` (5 agents) + `gpt-4.1` (Signal only) |
| Agent framework | LangGraph (Python 3.12) |
| Service runtime | FastAPI + uvicorn |
| Data | Supabase (Postgres + PostGIS) |
| Realtime | Supabase Realtime (Postgres logical replication) |
| Mobile | Expo / React Native + TypeScript, Android-only |
| Maps | Google Maps Routes API (`TRAFFIC_AWARE_OPTIMAL`) |
| Tracing | LangSmith |

## Topology

```
┌─────────────────────────────────────────────────────────────────┐
│  Mobile (Expo / React Native, Android)                          │
│    Driver mode      |    Dispatcher mode                        │
└──────────────────┬──────────────────────┬───────────────────────┘
                   │ supabase-js          │
                   ▼                      ▼
┌─────────────────────────────────────────────────────────────────┐
│  Supabase (Postgres + PostGIS + Realtime)                       │
│                                                                  │
│  Tables: hospitals, drivers, lights, incidents, ambulances,      │
│          notifications, light_holds, agent_runs, agent_traces,   │
│          routes_cache, llm_cache                                 │
│                                                                  │
│  Trigger: AFTER INSERT on incidents → pg_notify('incident_dispatch')
└──────────┬────────────────────────────────────┬─────────────────┘
           │ LISTEN incident_dispatch           │ writes via asyncpg
           ▼                                    ▲
┌─────────────────────────────────────────────────────────────────┐
│  Agent service (FastAPI + LangGraph)                             │
│                                                                  │
│  START → triage → {dispatch | post_incident (if routine)}        │
│  dispatch → conflict ∥ signal → notify → monitor → loop          │
│                                                                  │
│  Background: simulation_runner advances ambulance along polyline │
└──────────┬──────────────────────────────┬───────────────────────┘
           │ OpenAI                       │ Google Maps Routes
           ▼                              ▼
   ┌──────────────┐               ┌──────────────────┐
   │  gpt-4o-mini │               │  TRAFFIC_AWARE_  │
   │  gpt-4.1     │               │  OPTIMAL         │
   └──────────────┘               └──────────────────┘
```

## Agent graph

| Node | Tier | Tools | Output |
|---|---|---|---|
| **Triage** | cheap | — | `severity`, `aggression`, `justification` |
| **Dispatch** | cheap | Maps Routes, PostGIS `query_lights_along_route` | `polyline`, `eta_s`, `intersections[]`, `justification` |
| **Conflict** | cheap | PostGIS `query_drivers_near_polyline` | `conflicts[]` per driver |
| **Signal** | **smart** | queue-discharge math | `holds[]` with trade-off justification |
| **Notify** | cheap | DB write w/ `(incident, driver, tick)` dedupe | text in EN + UR |
| **Monitor** | (no LLM) | `_haversine_m` | advances tick, checks arrival |
| **Post-Incident** | cheap | Maps Routes (baseline) | outcome narrative |

Parallel branch (`conflict ∥ signal`) requires LangGraph reducers on `state.conflicts` and `state.light_holds` — see [state.py](../apps/agent/greenwave/state.py).

## Data model

See [packages/db/migrations/002_init.sql](../packages/db/migrations/002_init.sql) for the canonical schema.

Key invariants:
- `incidents.status` transitions: `dispatched → in_transit → arrived` (or `no_route` / `cancelled`).
- One `ambulances` row per incident (`UNIQUE (incident_id)`).
- Idempotency: `notifications` has `UNIQUE (incident_id, driver_id, monitor_tick)`. `agent_runs` has the same on `(incident_id, agent_name, monitor_tick)`.
- Realtime publication includes `ambulances`, `lights`, `notifications`, `incidents`.

## Mock vs live

`GREENWAVE_MODE=mock` (default) routes all external calls through [tools/mocks.py](../apps/agent/greenwave/tools/mocks.py). Polyline, ETA, intersections, conflicts, light holds, notifications all return fixtures derived from the Islamabad seed.

Switch to `live` only for:
- Integration tests against a real Supabase instance
- The final demo recording
- Manual `live`-mode debugging sessions

## Cost ceiling

Target: <$50 across 2 months.

| Service | Budget | How |
|---|---|---|
| OpenAI | $10–15 | `gpt-4o-mini` for 5 of 6 agents; `gpt-4.1` only for Signal; `llm_cache` on (model, prompt) hash |
| Google Maps Routes | $15–20 | `routes_cache` on (origin_h3, dest_h3, hour); hard $50 monthly cap in Google Cloud billing |
| Railway (agent) | $5–10 | Hobby tier; service idles when no incidents |
| Supabase | $0 | Free tier |
| EAS Build | $0 | Free tier (30/mo) |
| LangSmith | $0 | Free tier (5K traces/mo) |
