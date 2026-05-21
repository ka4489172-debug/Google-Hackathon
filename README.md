# GreenWave

**Smartphone-native emergency ambulance corridor for Pakistan**, orchestrated by a 6-agent LangGraph system. When a dispatcher creates an incident, GreenWave predicts the ambulance's path, identifies conflicting drivers, holds traffic lights green, and pushes per-driver instructions in English + Urdu — replacing what Opticom and C-V2X do with infrastructure.

---

## Why this exists

| Solution | Why it can't deploy in Pakistan |
|---|---|
| GTT Opticom (IR preemption) | Needs emitters on every ambulance + receivers on every light. No budget. |
| C-V2X (cellular V2X) | Needs chips in vehicles + roadside units. Not fully deployed even in the US/EU. |
| Waze + HAAS Alert | Cities must individually sign up. No Pakistani city has. |
| Dedicated ambulance lanes | Karachi got its first one in November 2025 — a single street, in a city of 16 million. |

**The software path is wide open.** A smartphone-based agentic corridor that uses existing GPS, existing maps, and existing 4G/5G — that's the only path that works in Pakistan in this decade.

---

## What it does

1. Dispatcher inserts an incident (patient condition + origin + destination).
2. Postgres `pg_notify` fires; the agent service picks it up and runs a 6-agent LangGraph:
   - **Triage** classifies severity (critical / urgent / routine).
   - **Dispatch** predicts the route + identifies traffic lights along it.
   - **Conflict + Signal** (parallel) find drivers in the corridor + decide which lights to hold.
   - **Notify** writes per-driver instructions in EN + Urdu (with dedupe).
   - **Monitor** loops every tick; reroutes mid-trip if the ambulance drifts >50m off the polyline or >20% off ETA.
   - **Post-Incident** writes the outcome report (time saved vs no-corridor baseline).
3. The mobile app subscribes to Supabase Realtime — drivers see banners, the dispatcher dashboard sees the ambulance move along the polyline and the lights flip color.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Mobile (Expo / React Native, Android)                          │
│    Driver mode      |    Dispatcher mode                        │
└──────────────────┬──────────────────────┬───────────────────────┘
                   │ supabase-js          │
                   ▼                      ▼
┌─────────────────────────────────────────────────────────────────┐
│  Supabase (Postgres + PostGIS + Realtime)                       │
│  Trigger: AFTER INSERT on incidents → pg_notify('incident_dispatch')
└──────────┬────────────────────────────────────┬─────────────────┘
           │ LISTEN incident_dispatch           │ writes via asyncpg
           ▼                                    ▲
┌─────────────────────────────────────────────────────────────────┐
│  Agent service (FastAPI + LangGraph, Python 3.12)               │
│  START → triage → dispatch → conflict ∥ signal → notify         │
│  → monitor → {loop | reroute → dispatch | post_incident}        │
│                                                                  │
│  Background: simulation_runner advances ambulance along polyline │
└──────────┬──────────────────────────────┬───────────────────────┘
           │ OpenAI (gpt-4o-mini + 4.1)   │ Google Maps Routes (mocked)
           ▼                              ▼
   ┌──────────────┐               ┌──────────────────┐
   │  gpt-4o-mini │               │  TRAFFIC_AWARE_  │
   │  gpt-4.1     │               │  OPTIMAL (mock)  │
   └──────────────┘               └──────────────────┘
```

Full architecture: [docs/architecture.md](docs/architecture.md). Per-agent contracts: [docs/agent-contracts.md](docs/agent-contracts.md). Original brief: [docs/Plan.txt](docs/Plan.txt).

---

## Stack

| Layer | Pick | Why |
|---|---|---|
| LLM | OpenAI `gpt-4o-mini` (5 agents) + `gpt-4.1` (Signal only) | Cheap-by-default; smart model only where reasoning matters |
| Agent framework | LangGraph (Python) | Native parallel branches + Postgres checkpointer |
| Backend | Supabase (Postgres + PostGIS + Realtime) | One service for DB + auth + realtime + storage |
| Mobile | Expo (React Native + TypeScript), Android-only | Single binary for driver + dispatcher modes |
| Maps | Google Maps Routes API (currently mocked) | TRAFFIC_AWARE_OPTIMAL routing when key is added |
| Tracing | LangSmith (optional) + native `agent_traces` table | Every node's reasoning captured |

---

## Repository layout

```
.
├── apps/
│   ├── agent/        # Python FastAPI + LangGraph agent service
│   └── mobile/       # Expo / React Native (Android)
├── packages/
│   ├── db/           # Supabase migrations + Islamabad seed
│   └── types/        # Shared TypeScript types
├── docs/
│   ├── Plan.txt
│   ├── architecture.md
│   └── agent-contracts.md
└── README.md
```

---

## Quick start

Prerequisites: Node 20+, pnpm 9+, Python 3.12+, [uv](https://docs.astral.sh/uv/), a Supabase project, an OpenAI API key.

```bash
# 1. Install deps
pnpm install
cd apps/agent && uv sync && cd ../..

# 2. Configure env
cp .env.example .env             # fill SUPABASE_*, OPENAI_API_KEY
cp apps/mobile/.env.example apps/mobile/.env

# 3. Apply schema + load Islamabad seed
pnpm db:migrate
pnpm db:seed

# 4. Run the agent service (mock mode by default; $0 cost)
pnpm dev:agent
# In another terminal:
pnpm dev:mobile        # opens Expo dev server with QR code
```

Scan the QR with **Expo Go** on an Android device on the same network. Pick "Dispatcher mode" → "Dispatch ambulance". Switch to another device (or another mode toggle) to see the driver experience.

---

## Mock vs live mode

`GREENWAVE_MODE=mock` (default) routes all external calls (Maps, OpenAI) through deterministic fixtures from [`apps/agent/greenwave/tools/mocks.py`](apps/agent/greenwave/tools/mocks.py). **Mock mode is free.** Use it for ~all development.

Switch to `GREENWAVE_MODE=live` only for:
- Integration testing against a real Supabase instance with real Maps + OpenAI
- The final demo recording
- One-off realism checks

---

## Demo flow

The dispatcher dashboard shows:
- A map of Islamabad with hospitals (cyan), drivers (orange), and 7 traffic lights along the G-10 → Shifa corridor (red/green/yellow)
- An active-incident card with severity pill, ETA, ambulance speed, and lights-held counter

Press **Dispatch ambulance**. Within ~5 seconds:
- Severity pill turns red (Triage → critical)
- A green polyline appears along the corridor (Dispatch)
- The red ambulance marker starts moving along it (Simulation runner)
- Lights flip green when held (Signal)
- Driver mode shows a banner: *"Move right in 200 meters. Ambulance approaching."* + Urdu translation

ETA, time-saved, lights-held, and notifications-sent all live-update from the agent's `agent_traces` table.

For a **before/after side-by-side** demo: run with `GREENWAVE_MODE=mock` first to show the corridor working, then disable Conflict + Signal + Notify in the graph to show how slow it is without the corridor. The Post-Incident agent writes both ETAs to `incidents.eta_final_s` and `incidents.eta_baseline_no_corridor_s` so the comparison number is auto-computed.

---

## Rubric story (CIRO Challenge 3)

| Criterion | Weight | How GreenWave hits it |
|---|---|---|
| **Agentic reasoning** | 20% | 6 specialized agents. Every output JSON includes a `justification` field — captured in `agent_traces` (and LangSmith if configured). Signal Agent's trade-off reasoning ("hold +7s adds 21s cross-traffic delay, saves 28s on critical path; severity=critical → favor corridor") is the headline. |
| **Situation detection** | 20% | Triage drives a severity-based `aggression` parameter that downstream agents read. Critical → full corridor; routine → no corridor at all. Monitor's reroute check (off-polyline + ETA drift) makes the system reactive, not just predictive. |
| **Action simulation & outcome** | 15% | Three visible state changes per run: lights flip (via `lights.state`), notifications appear (per-driver, in-app banner), ETA updates (initial → final → baseline-without-corridor). Post-Incident writes the outcome narrative. |
| **Technical implementation** | 10% | Idempotency on `agent_runs` PK + `notifications` UNIQUE prevents double-fires. Cross-tick dedupe prevents driver spam. Mid-trip reroute via PostGIS `ST_Distance`. `pg_notify` triggers the agent service from a single INSERT. |
| **Innovation & UX** | 10% | EN + Urdu instructions side-by-side. Per-driver targeting (not "ambulance nearby" broadcasts). Smartphone-only — deployable in Pakistan today, vs Opticom/C-V2X which need infrastructure that doesn't exist here. |

---

## Pakistan context

- **Rescue 1122**: advertises a 7-minute response time but is routinely defeated by traffic congestion in Karachi, Lahore, and Islamabad.
- **Edhi Foundation**: largest ambulance network in Pakistan, dialable at 115. *"An ambulance stuck in a traffic jam is an every-day occurrence on the streets of Karachi"* — Karachi Traffic Police.
- **Karachi's first dedicated ambulance lane**: opened November 2025 — a single street (Mansfield St, Saddar) in a city of 16+ million. Express Tribune called this woefully inadequate.

Software corridors scale where infrastructure can't.

---

## Cost so far

**$0**. All development uses mock mode. The plan budgets <$50 across the build window:
- OpenAI: ~$10–15 (cache-first, mini-heavy, gpt-4.1 only for Signal)
- Google Maps Routes: ~$15–20 (cached by `(origin_h3, dest_h3, hour)` for 1 hour)
- Railway (agent service): ~$5–10 hobby tier
- Supabase, LangSmith, EAS Build: $0 (free tiers)

---

## License & credits

Built for the **AISeekho2026 Antigravity Hackathon — Challenge 3 (CIRO)**.

Cites the IFAC 2020 queue-discharge preemption paper for the Signal Agent's hold-duration formula:

> `hold_duration_s = (queue_length / discharge_rate) + safety_margin`

Cites [USDOT V2X-Hub](https://github.com/usdot-fhwa-OPS/V2X-Hub) as "what we replace with software."
