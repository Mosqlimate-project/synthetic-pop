"""Spatial geometry helpers for synthpop-br.

All point-in-polygon work is vectorized with Shapely 2 (``contains_xy`` /
``STRtree``); the legacy implementation used row-wise ``apply`` calls which
were orders of magnitude slower.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from shapely import STRtree, contains_xy
from shapely import points as shapely_points
from shapely.geometry.base import BaseGeometry

from synthpop_br.config import SynthConfig

LOG = logging.getLogger(__name__)

__all__ = [
    "points_in_polygon",
    "points_within",
    "group_points_by_polygon",
    "RasterDensitySampler",
]


def points_within(
    xs: np.ndarray, ys: np.ndarray, polygon: BaseGeometry
) -> np.ndarray:
    """Return indices of points that fall inside ``polygon``."""
    mask = contains_xy(polygon, xs, ys)
    return np.flatnonzero(mask)


def group_points_by_polygon(
    xs: np.ndarray, ys: np.ndarray, polygons: list[BaseGeometry]
) -> dict[int, np.ndarray]:
    """Map polygon position -> indices of points falling inside it.

    Points outside every polygon are omitted.
    """
    if len(polygons) == 0 or len(xs) == 0:
        return {}
    tree = STRtree(polygons)
    pairs = tree.query(shapely_points(xs, ys), predicate="within")
    out: dict[int, list[int]] = {i: [] for i in range(len(polygons))}
    for pt_idx, poly_idx in zip(pairs[0], pairs[1], strict=True):
        out[int(poly_idx)].append(int(pt_idx))
    return {k: np.asarray(v, dtype=np.int64) for k, v in out.items() if v}


def points_in_polygon(
    polygon: BaseGeometry,
    n: int,
    rng: np.random.Generator,
    overestimate: float = 1.3,
    max_rounds: int = 25,
) -> np.ndarray:
    """Sample ``n`` points uniformly inside ``polygon`` via rejection sampling.

    Each round draws an inflated batch of uniform points over the polygon's
    bounding box and keeps the ones inside. The batch size accounts for the
    bbox/polygon area ratio plus a statistical margin, so typically one round
    suffices. Only the missing remainder is redrawn (the legacy implementation
    recomputed everything from scratch and could loop forever on small
    polygons).
    """
    if n <= 0:
        return np.empty((0, 2))
    minx, miny, maxx, maxy = polygon.bounds
    width, height = maxx - minx, maxy - miny
    if width <= 0 or height <= 0:
        raise ValueError(f"Degenerate polygon bounds: {polygon.bounds}")
    area_ratio = max(polygon.area / (width * height), 1e-9)

    collected = np.empty((0, 2))
    remaining = n
    for _ in range(max_rounds):
        batch = int((remaining / area_ratio) * overestimate) + 10
        xs = rng.uniform(minx, maxx, batch)
        ys = rng.uniform(miny, maxy, batch)
        inside = contains_xy(polygon, xs, ys)
        pts = np.column_stack((xs[inside], ys[inside]))
        take = min(len(pts), remaining)
        collected = np.concatenate([collected, pts[:take]])
        remaining = n - len(collected)
        if remaining <= 0:
            return collected
        overestimate = min(overestimate * 1.5, 10.0)
    LOG.warning(
        "Only %d/%d points sampled inside polygon after %d rounds; "
        "returning partial result",
        len(collected), n, max_rounds,
    )
    return collected


class RasterDensitySampler:
    """Sample points weighted by a population-density raster (e.g. WorldPop).

    Requires the optional ``worldpop`` extra (``pip install synthpop-br[worldpop]``).
    Cells with no population get zero probability, so simulated dwellings land
    where people actually live instead of uniformly over the tract polygon.
    """

    def __init__(self, raster_path: str | Path):
        try:
            import rasterio
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "RasterDensitySampler requires rasterio; "
                "install it with `pip install synthpop-br[worldpop]`"
            ) from exc
        self._rasterio = rasterio
        self.dataset = rasterio.open(raster_path)
        self.band = self.dataset.read(1)

    def sample(
        self,
        polygon: BaseGeometry,
        n: int,
        rng: np.random.Generator,
        cfg: SynthConfig | None = None,
    ) -> np.ndarray:
        """Draw ``n`` points inside ``polygon`` with probability proportional
        to raster cell population."""
        minx, miny, maxx, maxy = polygon.bounds
        window = self._rasterio.windows.from_bounds(
            minx, miny, maxx, maxy, transform=self.dataset.transform
        )
        row0 = max(int(window.row_off), 0)
        col0 = max(int(window.col_off), 0)
        rows = min(int(window.height) + 1, self.band.shape[0] - row0)
        cols = min(int(window.width) + 1, self.band.shape[1] - col0)
        if rows <= 0 or cols <= 0:
            LOG.warning("Raster window empty for polygon bounds; falling back to uniform")
            return points_in_polygon(polygon, n, rng)

        block = self.band[row0 : row0 + rows, col0 : col0 + cols].astype(np.float64)
        nodata = self.dataset.nodata
        if nodata is not None:
            block[block == nodata] = 0.0
        weights = np.clip(block.ravel(), 0, None)
        if weights.sum() <= 0:
            LOG.warning("Raster window has no population; falling back to uniform")
            return points_in_polygon(polygon, n, rng)

        probs = weights / weights.sum()
        cells = rng.choice(probs.size, size=n * 2, p=probs)
        r_idx, c_idx = np.divmod(cells, cols)
        # Uniform jitter inside each selected cell
        cell_w, cell_h = abs(self.dataset.transform.a), abs(self.dataset.transform.e)
        x = (col0 + c_idx + rng.random(cells.size)) * cell_w + self.dataset.transform.c
        y = self.dataset.transform.f - (row0 + r_idx + rng.random(cells.size)) * cell_h

        inside = contains_xy(polygon, x, y)
        xs_in, ys_in = x[inside], y[inside]
        if len(xs_in) > n:
            xs_in, ys_in = xs_in[:n], ys_in[:n]
        if len(xs_in) < n:
            extra = points_in_polygon(polygon, n - len(xs_in), rng)
            xs_in = np.concatenate([xs_in, extra[:, 0]])
            ys_in = np.concatenate([ys_in, extra[:, 1]])
        return np.column_stack((xs_in, ys_in))
