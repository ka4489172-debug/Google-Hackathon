-- 003_indexes.sql
-- Geo (GIST) + foreign-key + workload indexes.

-- GIST indexes for PostGIS geography columns
CREATE INDEX IF NOT EXISTS idx_drivers_position    ON drivers    USING GIST (position);
CREATE INDEX IF NOT EXISTS idx_lights_position     ON lights     USING GIST (position);
CREATE INDEX IF NOT EXISTS idx_ambulances_position ON ambulances USING GIST (position);
CREATE INDEX IF NOT EXISTS idx_incidents_origin    ON incidents  USING GIST (origin);
CREATE INDEX IF NOT EXISTS idx_incidents_route     ON incidents  USING GIST (route_geom);
CREATE INDEX IF NOT EXISTS idx_routes_cache_geom   ON routes_cache USING GIST (route_geom);

-- Hot-path filters
CREATE INDEX IF NOT EXISTS idx_incidents_active
  ON incidents (dispatched_at DESC)
  WHERE status IN ('dispatched', 'in_transit');

CREATE INDEX IF NOT EXISTS idx_notifications_driver_recent
  ON notifications (driver_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_incident
  ON notifications (incident_id);

CREATE INDEX IF NOT EXISTS idx_agent_traces_incident
  ON agent_traces (incident_id, created_at);

CREATE INDEX IF NOT EXISTS idx_light_holds_incident
  ON light_holds (incident_id);

CREATE INDEX IF NOT EXISTS idx_ambulances_incident
  ON ambulances (incident_id);
