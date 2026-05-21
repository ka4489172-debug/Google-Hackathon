-- 004_triggers.sql
-- pg_notify for dispatch, updated_at maintenance, Realtime publications.

-- ============================================================
-- Notify the agent service when a new incident is dispatched
-- ============================================================
CREATE OR REPLACE FUNCTION notify_incident_dispatch() RETURNS trigger AS $$
BEGIN
  PERFORM pg_notify('incident_dispatch', NEW.id::text);
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_incident_dispatch ON incidents;
CREATE TRIGGER trg_incident_dispatch
AFTER INSERT ON incidents
FOR EACH ROW
WHEN (NEW.status = 'dispatched')
EXECUTE FUNCTION notify_incident_dispatch();

-- ============================================================
-- updated_at maintenance
-- ============================================================
CREATE OR REPLACE FUNCTION touch_updated_at() RETURNS trigger AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_drivers_updated_at ON drivers;
CREATE TRIGGER trg_drivers_updated_at BEFORE UPDATE ON drivers
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

DROP TRIGGER IF EXISTS trg_ambulances_updated_at ON ambulances;
CREATE TRIGGER trg_ambulances_updated_at BEFORE UPDATE ON ambulances
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

DROP TRIGGER IF EXISTS trg_lights_updated_at ON lights;
CREATE TRIGGER trg_lights_updated_at BEFORE UPDATE ON lights
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

-- ============================================================
-- Realtime publications (so the mobile app sees state changes)
-- ============================================================
-- Supabase ships with a `supabase_realtime` publication. Add our tables.
DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE ambulances;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE lights;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE notifications;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE incidents;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
