#!/usr/bin/env node
// Apply SQL files from migrations/ or seed/ against SUPABASE_DB_URL.
// Usage: node scripts/run-sql.mjs <migrations|seed|reset>

import { readdirSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import dotenv from 'dotenv';
import pg from 'pg';

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = join(__dirname, '..');
// Load the repo-root .env so SUPABASE_DB_URL is available.
dotenv.config({ path: join(root, '..', '..', '.env') });

const mode = process.argv[2];
if (!mode) {
  console.error('Usage: run-sql.mjs <migrations|seed|reset>');
  process.exit(1);
}

const dbUrl = process.env.SUPABASE_DB_URL;
if (!dbUrl) {
  console.error('SUPABASE_DB_URL not set. Add it to the root .env file.');
  process.exit(1);
}

function listSql(dir) {
  return readdirSync(dir)
    .filter((f) => f.endsWith('.sql'))
    .sort()
    .map((f) => join(dir, f));
}

let files;
if (mode === 'migrations') {
  files = listSql(join(root, 'migrations'));
} else if (mode === 'seed') {
  files = listSql(join(root, 'seed'));
} else if (mode === 'reset') {
  files = [join(root, 'reset.sql')];
} else {
  console.error(`Unknown mode: ${mode}`);
  process.exit(1);
}

const client = new pg.Client({ connectionString: dbUrl });
await client.connect();

try {
  for (const file of files) {
    console.log(`→ ${file}`);
    const sql = readFileSync(file, 'utf8');
    await client.query(sql);
  }
  console.log(`✔ ${mode} complete (${files.length} file${files.length === 1 ? '' : 's'})`);
} catch (err) {
  console.error('✘ Failed:', err.message);
  process.exit(1);
} finally {
  await client.end();
}
