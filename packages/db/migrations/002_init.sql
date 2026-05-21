-- 002_init.sql
-- Core schema for GreenWave.

-- ============================================================
-- Enums
-- ============================================================
DO $$ BEGIN
  CREATE TYPE severity_t AS ENUM ('critical', 'urgent', 'routine');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE incident_status_t AS ENUM ('dispatched', 'in_transit', 'arrived', 'no_route', 'cancelled');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE light_state_t AS ENUM ('red', 'yellow', 'green', 'held');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE notify_action_t AS ENUM ('move_right', 'move_left', 'stop', 'hold_at_green', 'clear_lane');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE notify_severity_t AS ENUM ('info', 'warning', 'urgent');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE language_t AS ENUM ('en', 'ur');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ============================================================
-- Static reference data
-- ============================================================
CREATE TABLE IF NOT EXISTS hospitals (
  id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  name        TEXT NOT NULL,
  position    GEOGRAPHY(POINT, 4326) NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS drivers (
  id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  label        TEXT,
  position     GEOGRAPHY(POINT, 4326) NOT NULL,
  heading_deg  INT NOT NULL DEFAULT 0 CHECK (heading_deg BETWEEN 0 AND 359),
  speed_kph    INT NOT NULL DEFAULT 0,
  language     language_t NOT NULL DEFAULT 'en',
  push_token   TEXT,
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lights (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  label               TEXT,
  position            GEOGRAPHY(POINT, 4326) NOT NULL,
  state               light_state_t NOT NULL DEFAULT 'red',
  default_cycle_s     INT NOT NULL DEFAULT 60 CHECK (default_cycle_s > 0),
  last_phase_change   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  held_until          TIMESTAMPTZ,
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Runtime: incidents + ambulances
-- ============================================================
CREATE TABLE IF NOT EXISTS incidents (
  id                            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  patient_condition             TEXT,
  caller_description            TEXT,
  origin                        GEOGRAPHY(POINT, 4326) NOT NULL,
  destination                   GEOGRAPHY(POINT, 4326) NOT NULL,
  hospital_id                   UUID REFERENCES hospitals(id),
  severity                      severity_t,
  aggression                    NUMERIC(3, 2) CHECK (aggression BETWEEN 0 AND 1),
  status                        incident_status_t NOT NULL DEFAULT 'dispatched',
  route_polyline                JSONB,
  route_geom                    GEOGRAPHY(LINESTRING, 4326),
  eta_initial_s                 INT,
  eta_final_s                   INT,
  eta_baseline_no_corridor_s    INT,
  dispatched_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  arrived_at                    TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ambulances (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  incident_id   UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  position      GEOGRAPHY(POINT, 4326) NOT NULL,
  heading_deg   INT NOT NULL DEFAULT 0 CHECK (heading_deg BETWEEN 0 AND 359),
  speed_kph     INT NOT NULL DEFAULT 0,
  arc_length_m  INT NOT NULL DEFAULT 0,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ambulance_per_incident
  ON ambulances (incident_id);

-- ============================================================
-- Agent outputs
-- ============================================================
CREATE TABLE IF NOT EXISTS notifications (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  incident_id         UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  driver_id           UUID NOT NULL REFERENCES drivers(id),
  monitor_tick        INT NOT NULL DEFAULT 0,
  action              notify_action_t NOT NULL,
  severity            notify_severity_t NOT NULL DEFAULT 'warning',
  distance_m          INT,
  time_to_conflict_s  INT,
  message_en          TEXT NOT NULL,
  message_ur          TEXT NOT NULL,
  justification       TEXT,
  superseded_by       UUID REFERENCES notifications(id),
  acknowledged_at     TIMESTAMPTZ,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  -- Idempotency: one notification per (incident, driver, tick)
  UNIQUE (incident_id, driver_id, monitor_tick)
);

CREATE TABLE IF NOT EXISTS light_holds (
  id                       UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  incident_id              UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  light_id                 UUID NOT NULL REFERENCES lights(id),
  monitor_tick             INT NOT NULL DEFAULT 0,
  hold_duration_s          INT NOT NULL CHECK (hold_duration_s >= 0),
  cross_traffic_delay_s    INT NOT NULL DEFAULT 0,
  time_saved_s             INT NOT NULL DEFAULT 0,
  natural_green_at_arrival BOOLEAN NOT NULL DEFAULT FALSE,
  justification            TEXT,
  created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (incident_id, light_id, monitor_tick)
);

-- ============================================================
-- Agent observability
-- ============================================================
CREATE TABLE IF NOT EXISTS agent_runs (
  incident_id   UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  agent_name    TEXT NOT NULL,
  monitor_tick  INT NOT NULL DEFAULT 0,
  status        TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'success', 'failed', 'skipped')),
  error         TEXT,
  started_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at   TIMESTAMPTZ,
  PRIMARY KEY (incident_id, agent_name, monitor_tick)
);

CREATE TABLE IF NOT EXISTS agent_traces (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  incident_id   UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
  agent_name    TEXT NOT NULL,
  monitor_tick  INT NOT NULL DEFAULT 0,
  input_json    JSONB NOT NULL,
  output_json   JSONB,
  reasoning     TEXT,
  latency_ms    INT,
  success       BOOLEAN NOT NULL DEFAULT TRUE,
  error         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Caches (cost control)
-- ============================================================
CREATE TABLE IF NOT EXISTS routes_cache (
  cache_key    TEXT PRIMARY KEY,
  origin_lat   NUMERIC(8, 5) NOT NULL,
  origin_lng   NUMERIC(8, 5) NOT NULL,
  dest_lat     NUMERIC(8, 5) NOT NULL,
  dest_lng     NUMERIC(8, 5) NOT NULL,
  hour_bucket  INT NOT NULL CHECK (hour_bucket BETWEEN 0 AND 23),
  polyline     JSONB NOT NULL,
  eta_s        INT NOT NULL,
  distance_m   INT NOT NULL,
  route_geom   GEOGRAPHY(LINESTRING, 4326) NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS llm_cache (
  cache_key      TEXT PRIMARY KEY,
  model          TEXT NOT NULL,
  response_json  JSONB NOT NULL,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
