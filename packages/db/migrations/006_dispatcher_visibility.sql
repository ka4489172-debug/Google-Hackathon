-- 006_dispatcher_visibility.sql
-- Grant the anon role SELECT on agent_traces + light_holds so the dispatcher
-- dashboard can show agent reasoning + light-hold history. Caches and
-- agent_runs stay service-role-only.

GRANT SELECT ON agent_traces TO anon, authenticated;
GRANT SELECT ON light_holds  TO anon, authenticated;

-- Add these tables to the supabase_realtime publication so the dispatcher
-- gets live updates instead of polling.
DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE agent_traces;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  ALTER PUBLICATION supabase_realtime ADD TABLE light_holds;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
