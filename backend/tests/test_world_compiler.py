"""Offline regressions. Run this file as a script for uncached NASA integration checks."""
import asyncio
import json
from pathlib import Path
import sys

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.data.nasa_tap_client import NasaTapClient, TAP_URL, TapError
from backend.app.db.database import database
from backend.app.physics.habitat_engine import evaluate_structure
from backend.app.physics.world_compiler import WorldCompiler, starlight_hex
from backend.app.schemas.world import WorldConfig, WorldVisuals

# Captured from pscomppars via exact pl_name matches, not synthetic values.
TRAPPIST = dict(pl_name="TRAPPIST-1 e", hostname="TRAPPIST-1", sy_dist=12.42988881,
                pl_rade=.92, pl_bmasse=.692, pl_bmassprov="Mass", pl_dens=4.901605,
                pl_eqt=249.7, pl_insol=.646, pl_orbper=6.101013, st_teff=2566.,
                st_rad=.1192, st_spectype="M8.0 V", pl_orbsmax=.02925)
K2 = dict(pl_name="K2-18 b", hostname="K2-18", sy_dist=38.0266, pl_rade=2.37,
          pl_bmasse=8.92, pl_bmassprov="Mass", pl_dens=4.11, pl_eqt=284.,
          pl_insol=1.005, pl_orbper=32.939623, st_teff=3457., st_rad=.411,
          st_spectype="M2.5 V", pl_orbsmax=.1429)


@pytest.mark.parametrize("row,body", [(TRAPPIST, "ROCKY_EXOPLANET"), (K2, "SUB_NEPTUNE")])
def test_captured_rows(row, body):
    world = WorldCompiler.compile(row)
    assert world == WorldConfig.model_validate_json(WorldCompiler.compile(row).model_dump_json())
    assert world.body_class == body
    p = world.physics
    assert p.gravity_ms2 == pytest.approx(9.80665 * row["pl_bmasse"] / row["pl_rade"]**2)
    assert p.temp_mean_k == row["pl_eqt"]
    assert p.solar_flux_wm2 == 1361 * row["pl_insol"]
    assert world.visuals.sun_color_hex == "#FF9E6D"
    assert set(p.model_dump()) - {"estimated_fields", "gravity_ms2", "solar_flux_wm2"} <= set(p.estimated_fields)
    assert not {"gravity_ms2", "solar_flux_wm2"} & set(p.estimated_fields)
    assert set(WorldVisuals.model_fields) <= set(p.estimated_fields)
    if row is TRAPPIST:
        assert world.world_id == "exo_trappist-1_e"
        assert p.surface_traversable and p.surface_pressure_atm == .1
    else:
        assert not p.surface_traversable and world.altitude_modes == ["ORBIT"]
        assert evaluate_structure(world, "solar_array").failure_code == "NOT_TRAVERSABLE"


def test_fallbacks_and_boundaries():
    p = WorldCompiler.compile(dict(TRAPPIST, pl_bmasse=None, pl_insol=None, pl_eqt=None)).physics
    assert p.gravity_ms2 == pytest.approx(9.80665 * .92**1.58)
    assert p.solar_flux_wm2 == pytest.approx(850, rel=.04)
    assert {"gravity_ms2", "pl_bmasse", "solar_flux_wm2", "pl_eqt"} <= set(p.estimated_fields)
    p = WorldCompiler.compile(dict(TRAPPIST, pl_bmassprov="M-R relationship", st_teff=None,
                                   pl_insol=None, pl_eqt=520)).physics
    assert p.surface_pressure_atm == .001
    assert {"pl_bmasse", "gravity_ms2", "st_teff", "solar_flux_wm2"} <= set(p.estimated_fields)
    for radius, body in [(1.75, "ROCKY_EXOPLANET"), (3.5, "SUB_NEPTUNE"), (3.51, "GAS_GIANT")]:
        world = WorldCompiler.compile(dict(K2, pl_rade=radius, pl_bmasse=None))
        assert world.body_class == body
        assert "gravity_ms2" in world.physics.estimated_fields
    assert [starlight_hex(k) for k in (3799, 3800, 5200, 6000, 6001)] == [
        "#FF9E6D", "#FFD1A3", "#FFF5E8", "#FFF5E8", "#D6E8FF"]
    for changes in (dict(pl_rade=None), dict(pl_bmasse=-1), dict(pl_insol=None, pl_eqt=None, st_rad=None)):
        with pytest.raises(ValueError):
            WorldCompiler.compile(dict(K2, **changes))


def test_search_compile_cache_and_expiry(tmp_path):
    calls = []

    def respond(request):
        assert str(request.url).split("?")[0] == TAP_URL
        assert request.url.params["format"] == "json"
        query = request.url.params["query"]
        assert "TOP 15" in query and "FROM pscomppars" in query
        calls.append(query)
        return httpx.Response(200, json=[TRAPPIST if "TRAPPIST" in query else K2])

    async def check():
        path = tmp_path / "cache.sqlite"
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            async with database(path) as db:
                client = NasaTapClient(db, http)
                for invalid in ("", "  ", "a' OR 1=1", "a--", "%", "_", "x;", "x" * 81):
                    with pytest.raises(ValueError):
                        await client.search(invalid)
                hits = await client.search("TRAPPIST-1e")
                assert "LIKE UPPER('%TRAPPIST-1 e%')" in calls[0]
                first = await client.compile(hits[0].world_id)
                assert first == WorldCompiler.compile(TRAPPIST)
                assert len(calls) == 1
                rows = await db.execute_fetchall("SELECT raw_nasa_json FROM worlds_cache")
                assert json.loads(rows[0][0]) == TRAPPIST
            async with database(path) as db:
                client = NasaTapClient(db, http)
                assert await client.search("trappist-1 e") == hits
                assert await client.compile("TRAPPIST-1e") == first
                assert len(calls) == 1
                for table in ("worlds_cache", "tap_searches"):
                    await db.execute(f"UPDATE {table} SET fetched_at = datetime('now', '-25 hours')")
                assert await client.search("TRAPPIST-1e") == hits
                assert await client.compile("TRAPPIST-1 e") == first
                assert await client.compile("K2-18 b") == WorldCompiler.compile(K2)
                assert len(calls) == 3
                await db.execute("SELECT session_id FROM mission_sessions")
                await db.execute("SELECT tool_calls_json FROM action_logs")
    asyncio.run(check())


def test_tap_failures_are_not_negative_hits():
    responses = iter([httpx.ReadTimeout("timeout"), httpx.Response(503),
                      httpx.Response(200, json=[{}]), httpx.Response(200, json=[])])

    def respond(request):
        result = next(responses)
        if isinstance(result, Exception):
            raise result
        return result

    async def check():
        async with database(":memory:") as db, httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            client = NasaTapClient(db, http)
            for message in ("timed out", "unavailable", "Invalid"):
                with pytest.raises(TapError, match=message):
                    await client.search("K2")
            assert await client.search("K2") == await client.search("K2") == []
    asyncio.run(check())


async def live():
    async with database(":memory:") as db, httpx.AsyncClient() as http:
        client = NasaTapClient(db, http, timeout_s=75)
        for term, expected in [("TRAPPIST-1e", "ROCKY_EXOPLANET"), ("K2-18 b", "SUB_NEPTUNE")]:
            hits = await client.search(term)
            world = await client.compile(term)
            assert world.world_id in {hit.world_id for hit in hits}
            assert world.body_class == expected
            print("LIVE", world.display_name, world.body_class, world.active_altitude_mode,
                  f"g={world.physics.gravity_ms2:.5f} m/s^2", f"flux={world.physics.solar_flux_wm2:.3f} W/m^2")


if __name__ == "__main__":
    asyncio.run(live())
