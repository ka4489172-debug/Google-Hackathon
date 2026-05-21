-- 005_rls.sql
-- Row-level security policies.
--
-- Strategy: client (mobile app) uses the anon key and only reads operational
-- tables (ambulances, lights, notifications, incidents). The agent service
-- uses the service_role key and bypasses RLS entirely.
--
-- For the hackathon demo we keep policies permissive on read. Tighten before
-- any non-demo deployment.

-- ============================================================
-- ambulances: public read (so anyone watching the demo sees the marker)
-- ============================================================
ALTER TABLE ambulances ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS ambulances_public_read ON ambulances;
CREATE POLICY ambulances_public_read ON ambulances
  FOR SELECT USING (true);

-- ============================================================
-- lights: public read
-- ============================================================
ALTER TABLE lights ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS lights_public_read ON lights;
CREATE POLICY lights_public_read ON lights
  FOR SELECT USING (true);

-- ============================================================
-- incidents: public read (dispatcher view), insert via service_role only
-- ============================================================
ALTER TABLE incidents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS incidents_public_read ON incidents;
CREATE POLICY incidents_public_read ON incidents
  FOR SELECT USING (true);

DROP POLICY IF EXISTS incidents_anon_insert ON incidents;
CREATE POLICY incidents_anon_insert ON incidents
  FOR INSERT WITH CHECK (true);
-- Hackathon demo only: lets the dispatcher screen create incidents without auth.
-- Replace with `WITH CHECK (auth.role() = 'authenticated')` for any real deployment.

-- ============================================================
-- notifications: drivers see their own
-- ============================================================
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS notifications_public_read ON notifications;
-- Demo mode: any client can read any notification (so the dispatcher screen
-- can show what every driver is seeing). For a real driver app, replace with:
--   USING (driver_id::text = auth.uid()::text)
CREATE POLICY notifications_public_read ON notifications
  FOR SELECT USING (true);

DROP POLICY IF EXISTS notifications_ack_own ON notifications;
CREATE POLICY notifications_ack_own ON notifications
  FOR UPDATE USING (true) WITH CHECK (true);
-- Demo: any client can ack any notification. Tighten before production.

-- ============================================================
-- drivers: public read (dispatcher map shows them)
-- ============================================================
ALTER TABLE drivers ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS drivers_public_read ON drivers;
CREATE POLICY drivers_public_read ON drivers
  FOR SELECT USING (true);

-- ============================================================
-- hospitals: public read
-- ============================================================
ALTER TABLE hospitals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS hospitals_public_read ON hospitals;
CREATE POLICY hospitals_public_read ON hospitals
  FOR SELECT USING (true);

-- ============================================================
-- Service-role-only tables (no policies = no anon access)
-- ============================================================
-- agent_runs, agent_traces, light_holds, routes_cache, llm_cache:
-- RLS not enabled, no service grants. Only service_role can touch them.
-- (Supabase's anon role gets SELECT on tables without RLS by default, so
--  REVOKE explicitly.)
REVOKE ALL ON agent_runs    FROM anon, authenticated;
REVOKE ALL ON agent_traces  FROM anon, authenticated;
REVOKE ALL ON light_holds   FROM anon, authenticated;
REVOKE ALL ON routes_cache  FROM anon, authenticated;
REVOKE ALL ON llm_cache     FROM anon, authenticated;
