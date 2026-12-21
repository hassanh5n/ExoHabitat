"""Shared terrain, shadow, slope and timing checks. Use pytest -s for measurements."""
from math import atan, degrees, dist
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.data import get_world
from backend.app.physics.constants import TRANSMISSION
from backend.app.schemas.mission import ScoutPlan, ScoutRequest
from backend.app.spatial.generate_heightmaps import generate
from backend.app.spatial.site_scout import (
    DEFAULT_SUN, RoverGraph, scout, simplify, site_scores, solar_exposure,
)
from backend.app.spatial.terrain_grid import (
    HEIGHTMAPS, SIZE, STEP_M, TerrainGrid, grid_coords, world_coords,
)

WORLDS = ("mars", "moon", "titan", "europa")


@pytest.mark.parametrize("name", WORLDS)
def test_shared_png(name):
    world = get_world(name)
    grid = TerrainGrid.load(world)
    with Image.open(HEIGHTMAPS / (world.visuals.heightmap_id + ".png")) as image:
        assert image.mode == "L" and image.size == (128, 128)
        assert image.tobytes() == generate(name).tobytes()
        np.testing.assert_allclose(grid.height_m, np.asarray(image) / 255 * world.visuals.max_elevation_m)
    assert grid.height_m.min() == 0 and grid.height_m.max() == world.visuals.max_elevation_m
    assert world_coords((0, 0)) == [-100, 100]
    assert world_coords((127, 127)) == [100, -100]
    np.testing.assert_allclose(np.linalg.norm(grid.normals, axis=-1), 1)
    assert grid.slope_deg.max() > 25


def test_incline_and_rim_shadow():
    rows, cols = np.indices((SIZE, SIZE))
    ramp = TerrainGrid.from_heights(STEP_M * (.3 * cols - .4 * rows))
    np.testing.assert_allclose(ramp.slope_deg, degrees(atan(.5)))
    np.testing.assert_allclose(ramp.normals[60, 60], np.array([-.3, 1, -.4]) / np.sqrt(1.25))
    h = np.zeros_like(ramp.height_m)
    h[:, 80] = 10
    grid = TerrainGrid.from_heights(h)
    sun = solar_exposure(grid, (1, .5, 0))
    assert sun[50, 75] == 0
    assert sun[50, 60] == pytest.approx(1 / np.sqrt(5))
    assert sun[50, 95] == pytest.approx(1 / np.sqrt(5))
    assert not solar_exposure(grid, (1, -1, 0)).any()
    np.testing.assert_allclose(solar_exposure(grid, (0, 1, 0)), grid.normals[:, :, 1])


def test_gravity_obstacles_and_shortcuts():
    h = np.zeros((SIZE, SIZE))
    h[:, 40:] = .4
    grid = TerrainGrid.from_heights(h)
    low, high = (RoverGraph(grid, g) for g in (1.3, 9.8))
    assert high.costs[0, 1][10, 39] > low.costs[0, 1][10, 39]
    assert high.costs[0, -1][10, 40] == low.costs[0, -1][10, 40]
    # A narrow barrier has a deceptively flat central gradient at the crest.
    h[:90, 50] = 10
    graph = RoverGraph(TerrainGrid.from_heights(h), 3.72)
    start, goal = (75, 42), (75, 58)
    assert not graph.clear(world_coords(start), world_coords(goal))
    path = graph.astar(start, goal)
    assert max(r for r, c in path) > 90
    route = simplify(graph, path, world_coords(start))
    assert all(graph.clear(a, b) for a, b in zip(route, route[1:]))
    h[:, 50] = 10
    graph = RoverGraph(TerrainGrid.from_heights(h), 3.72)
    assert not graph.reachable(start)[goal]
    with pytest.raises(ValueError, match="No traversable"):
        graph.astar(start, goal)


def test_invalid_scout_requests():
    for name in ("venus", "jupiter", "sun"):
        with pytest.raises(ValueError, match="No traversable"):
            scout(get_world(name), ScoutRequest(world_id=name, rover_pos=[0, 0], objective="SOLAR"))
    with pytest.raises(ValueError, match="outside"):
        scout(get_world("moon"), ScoutRequest(world_id="moon", rover_pos=[101, 0], objective="SOLAR"))


@pytest.mark.parametrize("name", WORLDS)
@pytest.mark.parametrize("objective", ("SOLAR", "SHELTER", "BALANCED"))
def test_scout_benchmark(name, objective):
    world = get_world(name)
    req = ScoutRequest(world_id=name, rover_pos=[0, 0], objective=objective)
    before = perf_counter()
    plan = scout(world, req)
    scout_ms = 1000 * (perf_counter() - before)
    assert ScoutPlan.model_validate_json(plan.model_dump_json()) == plan
    route = plan.path_waypoints
    assert 10 <= len(route) <= 25 and route[0] == req.rover_pos and route[-1] == plan.best_site
    assert plan.total_distance_m == pytest.approx(sum(map(dist, route, route[1:])))
    grid = TerrainGrid.load(world)
    graph = RoverGraph(grid, world.physics.gravity_ms2)
    start = tuple(map(round, grid_coords(*req.rover_pos)))
    goal = tuple(map(round, grid_coords(*plan.best_site)))
    before = perf_counter()
    path = graph.astar(start, goal)
    astar_ms = 1000 * (perf_counter() - before)
    assert path[0] == start and path[-1] == goal
    slope_deg = max(grid.slope_deg[cell] for cell in path)
    grade_deg = max(degrees(atan(abs(grid.height_m[a] - grid.height_m[b]) / (STEP_M * dist(a, b))))
                    for a, b in zip(path, path[1:]))
    # Independently sample every simplified segment at <= 1/16 pixel intervals.
    route_deg = 0.
    for a, b in zip(route, route[1:]):
        assert graph.clear(a, b)
        samples = np.linspace(grid_coords(*a), grid_coords(*b), int(16 * dist(a, b) / STEP_M) + 2)
        r, c = np.rint(samples).astype(int).T
        route_deg = max(route_deg, grid.slope_deg[r, c].max())
    scores = site_scores(grid, solar_exposure(grid, DEFAULT_SUN), objective, TRANSMISSION[name, "SURFACE"])
    pads = graph.reachable(start) & (grid.slope_deg < 8)
    # Exact expected uniform random placement over legal, reachable pads.
    baseline = scores[pads].mean()
    gain_pct = 100 * (plan.site_score / baseline - 1)
    print(f"{name} {objective} A*={astar_ms:.2f}ms scout={scout_ms:.2f}ms "
          f"cell={slope_deg:.2f}deg grade={grade_deg:.2f}deg route={route_deg:.2f}deg "
          f"points={len(route)} score={plan.site_score:.3f} random={baseline:.3f} gain={gain_pct:.1f}%")
    assert max(slope_deg, grade_deg, route_deg) < 25
    assert plan.slope_deg < 8 and plan.site_score == pytest.approx(scores[pads].max())
    assert gain_pct > 40
    assert astar_ms < 150 and scout_ms < 150
