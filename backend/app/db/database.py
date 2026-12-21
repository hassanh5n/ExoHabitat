"""Async SQLite store. Cache timestamps are UTC ISO 8601 strings."""
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
from tempfile import gettempdir

import aiosqlite

from ..schemas.world import WorldConfig

TTL = timedelta(hours=24)
SCHEMA = Path(__file__).with_name("models.sql").read_text(encoding="utf-8")


@asynccontextmanager
async def database(path: str | Path | None = None):
    path = path or os.getenv("SQLITE_PATH") or Path(gettempdir()) / "exohabitat.db"
    async with aiosqlite.connect(path) as db:
        await db.executescript(SCHEMA)
        yield db
        await db.commit()


async def cached_world(db: aiosqlite.Connection, world_id: str) -> WorldConfig | None:
    async with db.execute(
        "SELECT compiled_config_json FROM worlds_cache WHERE world_id = ? AND fetched_at > ?",
        (world_id, (datetime.now(UTC) - TTL).isoformat()),
    ) as cursor:
        row = await cursor.fetchone()
    return WorldConfig.model_validate_json(row[0]) if row else None


async def cache_world(db: aiosqlite.Connection, world: WorldConfig, raw: dict,
                      fetched_at: str) -> None:
    await db.execute(
        """INSERT OR REPLACE INTO worlds_cache
           (world_id, display_name, source_type, raw_nasa_json, compiled_config_json, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (world.world_id, world.display_name, world.data_provenance, json.dumps(raw, allow_nan=False),
         world.model_dump_json(), fetched_at),
    )
    await db.commit()


async def cached_search(db: aiosqlite.Connection, query: str) -> tuple[list[dict], str] | None:
    async with db.execute(
        "SELECT rows_json, fetched_at FROM tap_searches WHERE query = ? AND fetched_at > ?",
        (query, (datetime.now(UTC) - TTL).isoformat()),
    ) as cursor:
        row = await cursor.fetchone()
    return (json.loads(row[0]), row[1]) if row else None


async def cache_search(db: aiosqlite.Connection, query: str, rows: list[dict]) -> str:
    now = datetime.now(UTC)
    await db.execute("DELETE FROM tap_searches WHERE fetched_at <= ?", ((now - TTL).isoformat(),))
    await db.execute("INSERT OR REPLACE INTO tap_searches VALUES (?, ?, ?)",
                     (query, json.dumps(rows, allow_nan=False), now.isoformat()))
    await db.commit()
    return now.isoformat()
