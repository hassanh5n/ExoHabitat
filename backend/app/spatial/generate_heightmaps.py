"""Regenerate the four synthetic terrain assets with the curated seeds."""
import numpy as np
from PIL import Image

from ..data import get_world
from .terrain_grid import HEIGHTMAPS, SIZE


def generate(world_id: str) -> Image.Image:
    # Distances here are pixels. Final relief is scaled by WorldVisuals on load.
    rng = np.random.default_rng(get_world(world_id).visuals.terrain_seed)
    y, x = np.indices((SIZE, SIZE), dtype=float)

    def noise(scale_px):
        n = int(np.ceil(SIZE / scale_px)) + 1
        source = rng.normal(size=(n, n)).astype(np.float32)
        return np.asarray(Image.fromarray(source).resize((SIZE, SIZE), Image.Resampling.BICUBIC))

    def crater(cx, cy, radius_px):
        r = np.hypot(x - cx, y - cy) / radius_px
        rim = .23 * np.exp(-((r - 1) / .16)**2)
        bowl = -.72 * np.maximum(0, 1 - r**2)**1.6
        return radius_px * (rim + bowl)

    h = 5.6 * noise(28) + 1.45 * noise(10) + .48 * noise(4) + .10 * noise(1)
    if world_id in ("mars", "moon"):
        h += crater(34, 36, 29) + crater(98, 84, 21)
        for _ in range(18 if world_id == "mars" else 36):
            h += crater(*rng.uniform(0, SIZE, 2), rng.uniform(3, 14))
        if world_id == "mars":
            # Eroded escarpment with sinuous channels and low wind ripples.
            h += 6 * np.tanh((y - 92 + 7 * noise(25)) / 6)
            h += .44 * np.sin(.83 * x + .26 * y + noise(14))
    elif world_id == "titan":
        # Smooth basin floors and parallel dunes deflected around higher ground.
        h += 1.4 * np.sin(.41 * x - .17 * y + 1.1 * noise(22))
        h += crater(91, 39, 32) + crater(30, 87, 23)
        h = np.maximum(h, -7) + .18 * noise(3)
    elif world_id == "europa":
        h += 6 * noise(42)
        # Fracture sets with paired ice ridges and a central trough.
        for angle in (.36, 1.93, 2.18):
            axis = x * np.cos(angle) + y * np.sin(angle) + 2 * noise(34)
            for offset in np.arange(axis.min(), axis.max(), rng.uniform(25, 40)):
                d = np.abs(axis - offset)
                h += 2.1 * np.exp(-((d - 3) / 2.2)**2) - .9 * np.exp(-(d / 1.8)**2)
    else:
        raise ValueError(world_id)
    # Grade a small central landing area, feathered into the surroundings.
    r = np.hypot(x - 63.5, y - 63.5)
    h = h + (np.mean(h[60:68, 60:68]) - h) * np.exp(-(r / 6)**2)
    return Image.fromarray(np.rint((h - h.min()) * 255 / np.ptp(h)).astype(np.uint8))


if __name__ == "__main__":
    HEIGHTMAPS.mkdir(parents=True, exist_ok=True)
    for name in ("mars", "moon", "titan", "europa"):
        path = HEIGHTMAPS / (get_world(name).visuals.heightmap_id + ".png")
        generate(name).save(path)
        print(path.name, path.stat().st_size, "bytes")
