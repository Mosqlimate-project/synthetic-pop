"""GeoPackage and Parquet writers.

GeoPackage is the recommended default output: a single portable file with the
spatial dwelling layer and the persons table as an attribute layer.
"""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd

from synthpop_br.households import DOMICILIO_COLUMNS, INDIVIDUO_COLUMNS

LOG = logging.getLogger(__name__)


def _write_layer(df, path: Path, layer: str) -> None:
    """Write one layer to a GeoPackage, replacing it if it already exists."""
    try:
        from pyogrio import list_layers, write_dataframe
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "GeoPackage output requires pyogrio>=0.7 (bundled with geopandas>=1.0)"
        ) from exc

    append = False
    if path.exists():
        existing = list_layers(path)
        append = bool(len(existing)) and layer in set(existing[:, 0])
    write_dataframe(df, path, layer=layer, driver="GPKG", append=append)


def save_gpkg(domicilios: gpd.GeoDataFrame, individuos: pd.DataFrame, path: str | Path) -> Path:
    """Write dwellings (spatial layer) and persons (attribute layer) to one GeoPackage."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    dom = domicilios[[c for c in DOMICILIO_COLUMNS + ["localizacao"] if c in domicilios.columns]]
    ind = individuos[[c for c in INDIVIDUO_COLUMNS + ["faixa_etaria"] if c in individuos.columns]]

    _write_layer(dom, path, "domicilios")
    _write_layer(ind, path, "individuos")
    LOG.info("Wrote %d dwellings and %d individuals to %s", len(dom), len(ind), path)
    return path


def save_parquet(
    domicilios: gpd.GeoDataFrame,
    individuos: pd.DataFrame,
    path: str | Path,
) -> tuple[Path, Path]:
    """Write dwellings (GeoParquet) and persons (Parquet).

    Returns the (dwellings, persons) file paths.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    dom_path = path.with_suffix(".geoparquet")
    ind_path = path.with_suffix(".individuos.parquet")

    dom = domicilios[[c for c in DOMICILIO_COLUMNS + ["localizacao"] if c in domicilios.columns]]
    ind = individuos[
        [c for c in INDIVIDUO_COLUMNS + ["faixa_etaria"] if c in individuos.columns]
    ]
    dom.to_parquet(dom_path, index=False)
    ind.to_parquet(ind_path, index=False)
    LOG.info("Wrote %s and %s", dom_path, ind_path)
    return dom_path, ind_path
