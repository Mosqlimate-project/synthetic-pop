"""Helpers to download IBGE data (SIDRA API) used by the synthesis pipeline.

Ported from the project's earlier ``old/source/stats.py`` so users can fetch
supporting aggregates without leaving Python. The bulk aggregate tables,
meshes and CNEFE files are still distributed as downloads from IBGE's portals;
the helpers below build the canonical URLs.
"""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import requests

LOG = logging.getLogger(__name__)

SIDRA_API = "https://apisidra.ibge.gov.br/values"
SIDRA_LEGACY = "https://servicodados.ibge.gov.br/api/v3/agregados"

#: WorldPop 1 km population raster for Brazil (2020 convergence year)
WORLDPOP_BRA_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/BRA/"
    "bra_ppp_2020_1km_Aggregated_UNadj.tif"
)


def get_sidra_table(
    table_id: int,
    territorial_level: int,
    geocode: str | int | list = "all",
    period: str | int | None = None,
    variables: str | list | None = None,
    classification: int | None = None,
    categories: str | list | None = None,
) -> pd.DataFrame:
    """Fetch a SIDRA table as a DataFrame.

    See https://apisidra.ibge.gov.br/home/ajuda for the parameter semantics.
    """
    params = {
        "t": table_id,
        "n": geocode if isinstance(geocode, str) else ",".join(map(str, geocode)),
    }
    if period is not None:
        params["p"] = str(period)
    if variables is not None:
        params["v"] = variables if isinstance(variables, str) else ",".join(map(str, variables))
    if classification is not None:
        params["c"] = str(classification)
    if categories is not None:
        params["c"] = f"{classification}/{categories if isinstance(categories, str) else ','.join(map(str, categories))}"
    url = f"{SIDRA_API}?{urlencode(params)}"
    LOG.info("Fetching SIDRA table %s", url)
    response = requests.get(url, timeout=120)
    response.raise_for_status()
    return pd.DataFrame(response.json())


def download_file(url: str, destination: str | Path, overwrite: bool = False) -> Path:
    """Download ``url`` to ``destination`` with streaming and basic caching."""
    destination = Path(destination)
    if destination.exists() and not overwrite:
        LOG.info("Cached file found at %s (use overwrite=True to refresh)", destination)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=600) as response:
        response.raise_for_status()
        with open(destination, "wb") as fh:
            for chunk in response.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    LOG.info("Downloaded %s -> %s", url, destination)
    return destination


def download_worldpop_raster(destination: str | Path = "cache/bra_ppp_2020_1km.tif",
                             overwrite: bool = False) -> Path:
    """Download the WorldPop 1 km Brazil population raster (for density-weighted
    dwelling placement, see :class:`synthpop_br.geometry.RasterDensitySampler`)."""
    return download_file(WORLDPOP_BRA_URL, destination, overwrite=overwrite)
