"""Read-only NASA Exoplanet Archive TAP access with a persistent 24 h cache."""
import re

import aiosqlite
import httpx

from ..db.database import cache_search, cache_world, cached_search, cached_world
from ..physics.world_compiler import WorldCompiler, world_id_for
from ..schemas.world import ExoplanetSearchHit, WorldConfig

TAP_URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
COLUMNS = ("pl_name, hostname, sy_dist, pl_rade, pl_bmasse, pl_bmassprov, pl_dens, "
           "pl_eqt, pl_insol, pl_orbper, st_teff, st_rad, st_spectype, pl_orbsmax")


class TapError(RuntimeError):
    """Archive unavailable or unexpected response. Never cache errors as misses."""


def _normalize(query: str) -> str:
    # TAP has no ADQL bind variables. Accept only literal name characters;
    # quotes, LIKE wildcards, comments and control characters are forbidden.
    if not re.fullmatch(r"[a-zA-Z0-9 .+()\-]{1,80}", query) or "--" in query:
        raise ValueError("Invalid planet search")
    term = " ".join(query.split())
    if not re.search("[A-Za-z0-9]", term):
        raise ValueError("Empty planet search")
    return re.sub(r"(?<=\d)([b-zB-Z])$", r" \1", term)


def _hit(row: dict) -> ExoplanetSearchHit:
    return ExoplanetSearchHit(world_id=world_id_for(row["pl_name"]), pl_name=row["pl_name"],
                               hostname=row["hostname"], sy_dist=row.get("sy_dist"))


class NasaTapClient:
    def __init__(self, db: aiosqlite.Connection, http: httpx.AsyncClient, *, timeout_s: float = 12):
        self.db = db
        self.http = http
        self.timeout_s = timeout_s

    async def _rows(self, term: str, *, exact: bool = False) -> tuple[list[dict], str]:
        key = ("=" if exact else "~") + term.lower()
        saved = await cached_search(self.db, key)
        if saved is not None:
            return saved
        condition = f"= UPPER('{term}')" if exact else f"LIKE UPPER('%{term}%')"
        query = (f"SELECT TOP 15 {COLUMNS} FROM pscomppars "
                 f"WHERE UPPER(pl_name) {condition} ORDER BY pl_name ASC")
        try:
            response = await self.http.get(TAP_URL, params={"query": query, "format": "json"},
                                           timeout=self.timeout_s)
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list) or len(rows) > 15:
                raise ValueError("Invalid result set")
            for row in rows:
                _hit(row)
        except httpx.TimeoutException as error:
            raise TapError("NASA TAP timed out") from error
        except httpx.HTTPError as error:
            raise TapError(f"NASA TAP unavailable: {error}") from error
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise TapError("Invalid NASA TAP response") from error
        return rows, await cache_search(self.db, key, rows)

    async def search(self, query: str) -> list[ExoplanetSearchHit]:
        rows, _ = await self._rows(_normalize(query))
        return [_hit(row) for row in rows]

    async def compile(self, name_or_id: str) -> WorldConfig:
        name = name_or_id
        if name.startswith("exo_"):
            name = name[4:].replace("_", " ")
        term = _normalize(name)
        world_id = world_id_for(term)
        world = await cached_world(self.db, world_id)
        if world is not None:
            return world
        # Reuse an exact match in a fresh search without extending its TTL.
        cached = await cached_search(self.db, "~" + term.lower())
        if cached is None or not any(world_id_for(r["pl_name"]) == world_id for r in cached[0]):
            cached = await self._rows(term, exact=True)
        rows, fetched_at = cached
        for row in rows:
            if world_id_for(row["pl_name"]) == world_id:
                world = WorldCompiler.compile(row)
                await cache_world(self.db, world, row, fetched_at)
                return world
        raise LookupError(f"Planet not found: {term}")
