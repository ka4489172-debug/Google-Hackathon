# @greenwave/agent

Python 3.12 FastAPI service that hosts the 6-agent LangGraph orchestration.

## Setup

Requires [uv](https://docs.astral.sh/uv/) (`pip install uv` or via the official installer).

```bash
cd apps/agent
uv sync                    # install deps into .venv
cp .env.example .env       # fill in Supabase + OpenAI later
uv run uvicorn greenwave.server:app --reload --port 8000
```

`GET /health` confirms the service is up.

## Mock mode (default)

`GREENWAVE_MODE=mock` makes all external calls (Maps, OpenAI) return fixture data from `greenwave/tools/mocks.py`. Use mock mode for ~all development to stay under the $50 budget.

Switch to `GREENWAVE_MODE=live` only for integration testing and the final demo.

## How a dispatch flows through

1. Mobile (or `POST /test/dispatch`) inserts a row into `incidents`.
2. Postgres `pg_notify('incident_dispatch', incident_id)` fires from the trigger in [004_triggers.sql](../../packages/db/migrations/004_triggers.sql).
3. The `dispatch_listener` background task in [server.py](greenwave/server.py) receives the notification and invokes the LangGraph.
4. The graph runs Triage → Dispatch → (Conflict ∥ Signal) → Notify → Monitor → … → PostIncident.
5. Every node writes a row to `agent_traces` and (if LangSmith is configured) to LangSmith.

## Layout

```
greenwave/
├── agents/             # one node per file
├── tools/              # external integrations (Maps, OpenAI, DB, mocks)
├── config.py           # Pydantic settings
├── state.py            # LangGraph TypedDict + Pydantic models
├── graph.py            # graph wiring
├── monitor.py          # monitor-loop node + continue/exit logic
├── simulation_runner.py # mock-mode ambulance interpolator
└── server.py           # FastAPI entrypoint + pg LISTEN worker
```
