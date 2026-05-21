# Agent contracts

Per-agent input/output schemas + cross-cutting concerns. Read this before modifying any node in [apps/agent/greenwave/agents/](../apps/agent/greenwave/agents/).

## Cross-cutting rules

Every agent node must:

1. **Be idempotent.** Use `claim_agent_run(incident, name, tick)` before LLM work. If it returns False, the node has already run for this triple — return early with `{}`.
2. **Write a trace.** On success AND failure. The trace row is the deliverable; LangSmith is a nice-to-have on top.
3. **Validate output via Pydantic.** Use `response_model=...` in `call_llm()`. Failed validation triggers one retry (configured in `tenacity`).
4. **Include a `justification` field.** Either as a top-level field or per-item. This is the rubric's 20% reasoning weight.
5. **Never call external services directly.** Route through `tools/maps.py`, `tools/llm.py`, `tools/db.py`. Mock mode is enforced at the wrapper layer.

## State merging for parallel branches

LangGraph runs `conflict` and `signal` in parallel after `dispatch`. Both write to `state` simultaneously. The fields they touch (`conflicts`, `light_holds`) are declared with `Annotated[list, operator.add]` in [state.py](../apps/agent/greenwave/state.py) — without that, LangGraph raises on the parallel fan-in.

The Monitor node clears these lists at the start of each tick so the next iteration accumulates fresh values, not the union with previous ticks.

## Reroute triggers

Monitor re-runs Dispatch when EITHER:

- **ETA drift**: `|remaining_distance / current_speed − remaining_eta| > 20% * remaining_eta`, OR
- **Off-polyline**: ambulance position is >50m from the nearest point on `route_geom`.

Not yet implemented (Week 3 work). The thresholds are tunable in [config.py](../apps/agent/greenwave/config.py): `reroute_eta_drift`, `reroute_offpath_m`.

## Driver ack flow

Driver tapping "I've moved" writes `notifications.acknowledged_at`. The Conflict Agent's next-tick query doesn't currently filter on this — but Notify's UNIQUE constraint on `(incident, driver, tick)` means we won't double-notify within a tick regardless.

**Decision (2026-05-21):** trust the ack. Don't re-verify position. If a driver lies, the next tick's conflict check will catch them again with a fresh notification.

## Notification dedupe

`notifications` table has `UNIQUE (incident_id, driver_id, monitor_tick)`. Within one tick we never produce two notifications for the same driver. Across ticks, the Notify Agent currently writes a new row per tick if a conflict persists — this is fine because the UI shows only the latest unacknowledged one.

If we want longer suppression windows later, add a 30-second `superseded_by` chain query before insert.

## TTS deferred

The plan originally included ElevenLabs Urdu pre-cache + Expo Speech for the distance prefix. Deferred to Week 5+ if time allows. Notifications ship as text-only in EN + UR. The driver app shows both lines side by side in the banner.

## Output schemas (summary)

```
TriageOutput:        severity, aggression, justification
DispatchOutput:      intersections[], justification     (polyline lives in state, not output)
ConflictOutput:      conflicts[{driver_id, action, ttc, justification, ...}], summary
SignalOutput:        holds[{light_id, hold_s, cross_traffic_s, time_saved_s, trade_off_justification, ...}],
                     total_time_saved_s, total_cross_traffic_cost_s, summary_justification
NotifyOutput:        notifications[{driver_id, action, distance_m, message_en, message_ur, ...}]
PostIncidentOutput:  eta_predicted_s, eta_baseline_no_corridor_s, actual_arrival_s,
                     time_saved_s, narrative
```

Each model lives in its agent file under `apps/agent/greenwave/agents/`.
