"""Loader for census-tract meshes (IBGE shapefiles/geopackages)."""

from __future__ import annotations

import geopandas as gpd

from synthpop_br.data.aggregates import normalize_sector_codes

# Attributes carried through to the generated dwellings
MESH_ATTRIBUTES = (
    "CD_SETOR",
    "SITUACAO",
    "NM_UF",
    "NM_MUN",
    "NM_DIST",
    "NM_SUBDIST",
    "NM_BAIRRO",
    "NM_AGLOM",
    "NM_RGINT",
)


def load_mesh(path: str, municipio: str | None = None) -> gpd.GeoDataFrame:
    """Load a census-tract mesh, optionally filtering to one municipality.

    Sector codes (``CD_SETOR``) are normalised to strings.
    """
    mesh = gpd.read_file(path)
    if municipio is not None and "NM_MUN" in mesh.columns:
        mesh = mesh[mesh["NM_MUN"] == municipio]
    missing = [c for c in MESH_ATTRIBUTES if c not in mesh.columns]
    if missing:
        raise KeyError(f"Mesh is missing expected columns: {missing}")
    mesh = mesh[list(MESH_ATTRIBUTES) + ["geometry"]].copy()
    mesh["CD_SETOR"] = normalize_sector_codes(mesh["CD_SETOR"]).values
    return mesh.reset_index(drop=True)
