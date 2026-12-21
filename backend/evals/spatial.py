"""Compare the selected site to the exact uniform mean over legal reachable pads."""
from math import atan, degrees, dist
from time import perf_counter

import numpy as np

from backend.app.data import get_world
from backend.app.physics.constants import TRANSMISSION
from backend.app.schemas.benchmark import SpatialResult
from backend.app.schemas.mission import ScoutRequest
from backend.app.spatial.site_scout import DEFAULT_SUN, RoverGraph, scout, site_scores, solar_exposure
from backend.app.spatial.terrain_grid import SIZE, STEP_M, TerrainGrid, grid_coords


def spatial_checks():
    for name in ("mars", "moon", "titan", "europa", "synthetic_crater"):
        synthetic = name == "synthetic_crater"
        world = get_world("mars" if synthetic else name)
        grid = TerrainGrid.load(world)
        if synthetic:
            # Fifth stress fixture: a pit with steep rims on the Jezero map.
            r, c = np.indices((SIZE, SIZE))
            depth_m = np.clip(12 - np.hypot(r - 36, c - 63), 0, 6) * STEP_M
            grid = TerrainGrid.from_heights(grid.height_m - depth_m)
        req = ScoutRequest(world_id=world.world_id, rover_pos=[0., 0.], objective="BALANCED")
        before = perf_counter()
        plan = scout(world, req, grid=grid)
        elapsed_ms = (perf_counter() - before) * 1000
        graph = RoverGraph(grid, world.physics.gravity_ms2)
        start = tuple(map(round, grid_coords(*req.rover_pos)))
        goal = tuple(map(round, grid_coords(*plan.best_site)))
        path = graph.astar(start, goal)
        slope_deg = max(grid.slope_deg[cell] for cell in path)
        grade_deg = max((degrees(atan(abs(grid.height_m[a] - grid.height_m[b]) /
                         (STEP_M * dist(a, b)))) for a, b in zip(path, path[1:])), default=0.)
        route = plan.path_waypoints
        clear = route[0] == req.rover_pos and route[-1] == plan.best_site
        for a, b in zip(route, route[1:]):
            clear = clear and graph.clear(a, b)
            cells = np.linspace(grid_coords(*a), grid_coords(*b), int(16 * dist(a, b) / STEP_M) + 2)
            slope_deg = max(slope_deg, grid.slope_deg[tuple(np.rint(cells).astype(int).T)].max())
        scores = site_scores(grid, solar_exposure(grid, DEFAULT_SUN), req.objective,
                             TRANSMISSION[world.world_id, "SURFACE"])
        legal = scores[graph.reachable(start) & (grid.slope_deg < 8)]
        mean = float(legal.mean())
        gain_pct = 100 * (plan.site_score / mean - 1)
        passed = (clear and max(slope_deg, grade_deg) < 25 and plan.slope_deg < 8
                  and plan.site_score == legal.max() and gain_pct > 40)
        yield SpatialResult(terrain=name if synthetic else world.visuals.heightmap_id,
                            resolution=SIZE, compute_ms=elapsed_ms, max_slope_deg=float(slope_deg),
                            max_grade_deg=float(grade_deg), route_clear=clear, site_score=plan.site_score,
                            random_mean=mean, gain_pct=gain_pct, passed=bool(passed))
