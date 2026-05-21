# @greenwave/db

Supabase migrations + seed data for GreenWave.

## Running

Set `SUPABASE_DB_URL` in the root `.env` (use the **Direct connection** URL from the Supabase dashboard, not the pooler — migrations need a real session).

```bash
pnpm db:migrate   # apply all migrations in order
pnpm db:seed      # insert Islamabad hospitals, lights, drivers
pnpm db:reset     # DROP all GreenWave tables (destructive!)
```

## Migration order

1. `001_extensions.sql` — `uuid-ossp`, `postgis`
2. `002_init.sql` — enums + all tables
3. `003_indexes.sql` — GIST indexes for PostGIS + foreign-key indexes
4. `004_triggers.sql` — `pg_notify` for incident dispatch, `updated_at` triggers, Realtime publications
5. `005_rls.sql` — row-level security policies

## Generating TypeScript types

After applying migrations, regenerate types for the mobile app:

```bash
export SUPABASE_PROJECT_REF=<your-ref>
pnpm --filter=@greenwave/db gen-types
```

Output: `packages/types/src/supabase.gen.ts`.
