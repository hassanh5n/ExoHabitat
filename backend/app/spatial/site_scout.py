"""Rank reachable build pads, then plan and simplify a slope-safe rover route."""
from heapq import heappop, heappush
from math import dist, hypot, sqrt, tan, radians

import numpy as np

from ..physics.constants import MAX_PRESSURE_ATM, MAX_TEMP_K, TRANSMISSION
from ..schemas.mission import ScoutPlan, ScoutRequest
from ..schemas.world import WorldConfig
from .terrain_grid import Cell, SIZE, STEP_M, TerrainGrid, grid_coords, world_coords

SLOPE_LIMIT_DEG = 25
# Low-angle snapshot in world (x, y, z), overridable by the scene.
DEFAULT_SUN = (1., .30, .25)
DIRECTIONS = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1), (-1, 1), (1, -1))


def _slices(delta: int) -> slice:
    return slice(max(0, -delta), min(SIZE, SIZE - delta))


def solar_exposure(grid: TerrainGrid, sun: tuple[float, float, float]) -> np.ndarray:
    """Direct irradiance fraction. March toward the sun in dominant-axis pixel steps."""
    norm = hypot(*sun)
    if not np.isfinite(norm) or norm == 0:
        raise ValueError("Invalid sun direction")
    sx, sy, sz = np.asarray(sun) / norm
    if sy <= 0:
        return np.zeros_like(grid.slope_deg)
    exposure = np.clip(grid.normals @ (sx, sy, sz), 0, 1)
    stride = max(abs(sx), abs(sz))
    if not stride:
        return exposure
    rise_m = STEP_M * sy / stride
    h = grid.height_m
    relief_m = np.ptp(h)
    for step in range(1, SIZE):
        if step * rise_m >= relief_m:
            break
        dr, dc = round(-sz / stride * step), round(sx / stride * step)
        here = _slices(dr), _slices(dc)
        ahead = _slices(-dr), _slices(-dc)
        exposure[here][h[ahead] > h[here] + step * rise_m] = 0
    return exposure


def site_scores(grid: TerrainGrid, exposure: np.ndarray, objective: str,
                transmission: float) -> np.ndarray:
    flatness = np.maximum(0, 1 - grid.slope_deg / 12)
    # A nearby wall rising at least 45 degrees gives full local shelter credit.
    h = grid.height_m
    shelter = np.zeros_like(flatness)
    for dr, dc in DIRECTIONS:
        for steps in (3, 6, 10):
            here = _slices(dr * steps), _slices(dc * steps)
            ahead = _slices(-dr * steps), _slices(-dc * steps)
            rise = (h[ahead] - h[here]) / (steps * STEP_M * hypot(dr, dc))
            np.maximum(shelter[here], rise, out=shelter[here])
    flat, solar, wall = {"SOLAR": (.35, .60, .05), "SHELTER": (.35, .05, .60),
                         "BALANCED": (.45, .35, .20)}[objective]
    solar *= transmission
    scores = (flat * flatness + solar * exposure + wall * np.minimum(shelter, 1)) / (flat + solar + wall)
    return np.where(grid.slope_deg < SLOPE_LIMIT_DEG, scores, 0)


class RoverGraph:
    """Eight-connected grid. An edge must satisfy both cell and actual grade limits."""

    def __init__(self, grid: TerrainGrid, gravity_ms2: float):
        self.passable = grid.slope_deg < SLOPE_LIMIT_DEG
        self.costs = {}
        self.edges = []
        for dr, dc in DIRECTIONS:
            here = _slices(dr), _slices(dc)
            there = _slices(-dr), _slices(-dc)
            distance_m = STEP_M * hypot(dr, dc)
            dh_m = grid.height_m[there] - grid.height_m[here]
            valid = self.passable[here] & self.passable[there]
            valid &= np.abs(dh_m) < distance_m * tan(radians(SLOPE_LIMIT_DEG))
            if dr and dc:
                # A rover cannot squeeze between two touching obstacles.
                valid &= self.passable[here[0], there[1]] & self.passable[there[0], here[1]]
            cost = np.zeros_like(grid.slope_deg)
            cost[here] = valid * distance_m * (
                1 + .08 * grid.slope_deg[there] + .15 * np.maximum(0, dh_m) * gravity_ms2 / 3.72)
            self.costs[dr, dc] = cost
            self.edges.append((here, there, valid))

    def reachable(self, start: Cell) -> np.ndarray:
        if not self.passable[start]:
            raise ValueError("Rover starts on impassable terrain")
        reached = np.zeros_like(self.passable)
        reached[start] = True
        count = 0
        while count != (updated := np.count_nonzero(reached)):
            count = updated
            for here, there, valid in self.edges:
                reached[there] |= reached[here] & valid
        return reached

    def astar(self, start: Cell, goal: Cell) -> list[Cell]:
        """Octile distance is an admissible lower bound on the weighted path cost."""
        if not self.passable[start] or not self.passable[goal]:
            raise ValueError("Impassable endpoint")
        rows, cols = np.ogrid[:SIZE, :SIZE]
        dy, dx = abs(rows - goal[0]), abs(cols - goal[1])
        bound_m = (np.maximum(dx, dy) + sqrt(2) * np.minimum(dx, dy)) * STEP_M
        # Use flat Python indices in the heap loop to avoid per-edge NumPy
        # scalar conversions. Boundary and impassable edges already cost zero.
        heuristic = bound_m.ravel().tolist()
        moves = [(dr * SIZE + dc, edge.ravel().tolist())
                 for (dr, dc), edge in self.costs.items()]
        source = int(start[0] * SIZE + start[1])
        target = int(goal[0] * SIZE + goal[1])
        costs = [float("inf")] * (SIZE * SIZE)
        costs[source] = 0
        parent = [-1] * (SIZE * SIZE)
        queue = [(heuristic[source], 0., source)]
        while queue:
            _, spent, cell = heappop(queue)
            if spent > costs[cell]:
                continue
            if cell == target:
                path = []
                while cell != -1:
                    path.append(divmod(cell, SIZE))
                    cell = parent[cell]
                return path[::-1]
            for offset, edges in moves:
                edge = edges[cell]
                if not edge:
                    continue
                nxt = cell + offset
                candidate = spent + edge
                if candidate < costs[nxt]:
                    costs[nxt] = candidate
                    parent[nxt] = cell
                    heappush(queue, (candidate + heuristic[nxt], candidate, nxt))
        raise ValueError("No traversable route")

    def clear(self, a: list[float], b: list[float]) -> bool:
        """Walk every crossed grid boundary, including simultaneous corner crossings."""
        y, x = grid_coords(*a)
        end_y, end_x = grid_coords(*b)
        r, c = round(y), round(x)
        target = round(end_y), round(end_x)
        if not self.passable[r, c]:
            return False
        dr = 1 if end_y > y else -1
        dc = 1 if end_x > x else -1
        while (r, c) != target:
            ty = (r + .5 * dr - y) / (end_y - y) if r != target[0] else np.inf
            tx = (c + .5 * dc - x) / (end_x - x) if c != target[1] else np.inf
            step = (dr if ty <= tx + 1e-10 else 0, dc if tx <= ty + 1e-10 else 0)
            if not self.costs[step][r, c]:
                return False
            r, c = r + step[0], c + step[1]
        return True


def simplify(graph: RoverGraph, path: list[Cell], origin_m: list[float]) -> list[list[float]]:
    """Douglas-Peucker with line-of-sight checks and subdivision for short routes."""
    points = [world_coords(cell) for cell in path]
    if origin_m != points[0]:
        points.insert(0, origin_m)
    if len(points) == 1:
        return points  # Already at the goal.

    def reduce_segment(start, end, tolerance_m):
        if end == start + 1:
            return [points[start]]
        a, b = points[start], points[end]
        dx, dz = b[0] - a[0], b[1] - a[1]
        deviations = [abs(dx * (z - a[1]) - dz * (x - a[0])) for x, z in points[start+1:end]]
        farthest = max(deviations)
        if farthest <= tolerance_m * hypot(dx, dz) and graph.clear(a, b):
            return [a]
        split = start + 1 + deviations.index(farthest) if farthest else (start + end) // 2
        return reduce_segment(start, split, tolerance_m) + reduce_segment(split, end, tolerance_m)

    for tolerance_m in (.7, 1.5, 3., 8., 200.):
        route = reduce_segment(0, len(points) - 1, tolerance_m) + [points[-1]]
        if len(route) <= 25:
            break
    if len(route) > 25:
        raise ValueError("Cannot safely simplify route to 25 waypoints")
    while len(route) < 10:
        i = max(range(1, len(route)), key=lambda j: dist(route[j-1], route[j]))
        route.insert(i, [(a + b) / 2 for a, b in zip(route[i-1], route[i])])
    return route


def scout(world: WorldConfig, request: ScoutRequest, *,
          sun: tuple[float, float, float] = DEFAULT_SUN, grid: TerrainGrid | None = None) -> ScoutPlan:
    p = world.physics
    if request.world_id != world.world_id:
        raise ValueError("Scout request refers to a different world")
    if (world.active_altitude_mode != "SURFACE" or not p.surface_traversable
            or p.temp_mean_k > MAX_TEMP_K or p.surface_pressure_atm > MAX_PRESSURE_ATM):
        raise ValueError("No traversable surface for this rover")
    if grid is None:
        grid = TerrainGrid.load(world)
    graph = RoverGraph(grid, p.gravity_ms2)
    row, col = grid_coords(*request.rover_pos)
    start = round(row), round(col)
    pads = graph.reachable(start) & (grid.slope_deg < 8)
    if not pads.any():
        raise ValueError("No reachable level build pad")
    exposure = solar_exposure(grid, sun)
    transmission = TRANSMISSION.get((world.world_id, "SURFACE"), 1.)
    scores = site_scores(grid, exposure, request.objective, transmission)
    goal = np.unravel_index(np.argmax(np.where(pads, scores, -1)), scores.shape)
    path = graph.astar(start, goal)
    route = simplify(graph, path, request.rover_pos)
    distance_m = sum(map(dist, route, route[1:]))
    # Gameplay energy proxy: 500 weighted metres per full battery.
    weighted_m = sum(graph.costs[b[0]-a[0], b[1]-a[1]][a] for a, b in zip(path, path[1:]))
    return ScoutPlan(best_site=world_coords(goal), site_score=float(scores[goal]),
                     slope_deg=float(grid.slope_deg[goal]), solar_exposure=float(exposure[goal]),
                     path_waypoints=route, total_distance_m=distance_m,
                     estimated_battery_pct=min(100., float(weighted_m) / 5))
