"""The PNG's top-left vertex is (-100, +100) m in world (x, z)."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..schemas.world import WorldConfig

HEIGHTMAPS = Path(__file__).resolve().parents[3] / "frontend" / "public" / "heightmaps"
SIZE = 128
SPAN_M = 200.0
STEP_M = SPAN_M / (SIZE - 1)
HALF_M = SPAN_M / 2
Cell = tuple[int, int]


def grid_coords(x_m: float, z_m: float) -> tuple[float, float]:
    if not (-HALF_M <= x_m <= HALF_M and -HALF_M <= z_m <= HALF_M):
        raise ValueError("Rover position outside the terrain")
    return (HALF_M - z_m) / STEP_M, (HALF_M + x_m) / STEP_M


def world_coords(cell: Cell) -> list[float]:
    row, col = cell
    return [col * STEP_M - HALF_M, HALF_M - row * STEP_M]


@dataclass(frozen=True)
class TerrainGrid:
    height_m: np.ndarray
    normals: np.ndarray
    slope_deg: np.ndarray

    @classmethod
    def load(cls, world: WorldConfig):
        visual = world.visuals
        if not visual.heightmap_id.replace("_", "").isalnum():
            raise ValueError("Invalid heightmap id")
        with Image.open(HEIGHTMAPS / f"{visual.heightmap_id}.png") as image:
            if image.size != (SIZE, SIZE) or image.mode != "L":
                raise ValueError("Expected a 128x128 grayscale heightmap")
            return cls.from_heights(np.asarray(image, dtype=float) * (visual.max_elevation_m / 255))

    @classmethod
    def from_heights(cls, height_m: np.ndarray):
        if height_m.shape != (SIZE, SIZE) or not np.isfinite(height_m).all():
            raise ValueError("Invalid height grid")
        dz, dx = np.gradient(height_m, -STEP_M, STEP_M)
        slope_deg = np.degrees(np.arctan(np.hypot(dx, dz)))
        normals = np.stack((-dx, np.ones_like(dx), -dz), axis=-1)
        normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
        return cls(height_m, normals, slope_deg)
