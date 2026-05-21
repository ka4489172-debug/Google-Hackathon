"""Apply migration / seed SQL files via asyncpg.

Fallback for when Node + pnpm aren't installed yet. Reads SUPABASE_DB_URL
from the repo root .env.

Usage (from apps/agent):
  uv run python scripts/apply_sql.py migrate     # apply all migrations
  uv run python scripts/apply_sql.py seed        # load Islamabad seed
  uv run python scripts/apply_sql.py reset       # destructive: drop all GW objects
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
DB_PKG = REPO_ROOT / "packages" / "db"

load_dotenv(REPO_ROOT / ".env")
import os

DB_URL = os.environ.get("SUPABASE_DB_URL")


def _list_sql(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.sql") if p.is_file())


async def _run(files: list[Path]) -> None:
    if not DB_URL:
        print("ERROR: SUPABASE_DB_URL not set in root .env", file=sys.stderr)
        sys.exit(1)
    conn = await asyncpg.connect(DB_URL)
    try:
        for f in files:
            print(f"-> {f.relative_to(REPO_ROOT)}")
            await conn.execute(f.read_text(encoding="utf-8"))
        print(f"OK done ({len(files)} file{'s' if len(files) != 1 else ''})")
    finally:
        await conn.close()


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"migrate", "seed", "reset"}:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "migrate":
        files = _list_sql(DB_PKG / "migrations")
    elif cmd == "seed":
        files = _list_sql(DB_PKG / "seed")
    else:
        files = [DB_PKG / "reset.sql"]
    asyncio.run(_run(files))


if __name__ == "__main__":
    main()
