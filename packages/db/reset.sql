-- reset.sql — DESTRUCTIVE. Drops everything GreenWave created.
-- Run with: pnpm db:reset

DROP TABLE IF EXISTS llm_cache         CASCADE;
DROP TABLE IF EXISTS routes_cache      CASCADE;
DROP TABLE IF EXISTS agent_traces      CASCADE;
DROP TABLE IF EXISTS agent_runs        CASCADE;
DROP TABLE IF EXISTS light_holds       CASCADE;
DROP TABLE IF EXISTS notifications     CASCADE;
DROP TABLE IF EXISTS ambulances        CASCADE;
DROP TABLE IF EXISTS incidents         CASCADE;
DROP TABLE IF EXISTS lights            CASCADE;
DROP TABLE IF EXISTS drivers           CASCADE;
DROP TABLE IF EXISTS hospitals         CASCADE;

DROP FUNCTION IF EXISTS notify_incident_dispatch() CASCADE;
DROP FUNCTION IF EXISTS touch_updated_at()         CASCADE;

DROP TYPE IF EXISTS notify_severity_t  CASCADE;
DROP TYPE IF EXISTS notify_action_t    CASCADE;
DROP TYPE IF EXISTS light_state_t      CASCADE;
DROP TYPE IF EXISTS incident_status_t  CASCADE;
DROP TYPE IF EXISTS severity_t         CASCADE;
DROP TYPE IF EXISTS language_t         CASCADE;
