"""Visualization exports: GeoJSON for desktop GIS and a self-contained HTML map.

* :func:`save_geojson` writes dwellings and persons (as points at their dwelling
  location) — load directly in QGIS, uMap, geojson.io, kepler.gl, etc.
* :func:`save_html` writes a single interactive Leaflet HTML that opens in any
  browser with no server or extra dependencies (basemap tiles come from a CDN).
"""

from __future__ import annotations

import html as _html
import json
import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

LOG = logging.getLogger(__name__)

TIPO_COLORS = {
    "permanente": "#1f77b4",
    "improvisado": "#ff7f0e",
    "coletivo": "#9467bd",
}
SEXO_COLORS = {"M": "#4477aa", "F": "#ee6677"}


def persons_as_points(
    domicilios: gpd.GeoDataFrame, individuos: pd.DataFrame
) -> gpd.GeoDataFrame:
    """Attach each person to their dwelling's location.

    Persons whose dwelling has no geometry are dropped from the returned
    GeoDataFrame (counted in a warning).
    """
    ids = domicilios["domicilio"].to_numpy()
    xs = domicilios.geometry.x.to_numpy()
    ys = domicilios.geometry.y.to_numpy()
    valid = np.isfinite(xs) & np.isfinite(ys)
    lookup_x = dict(zip(ids[valid], xs[valid], strict=True))
    lookup_y = dict(zip(ids[valid], ys[valid], strict=True))

    home = individuos["id_domicilio"]
    has_home = home.notna()
    px = home.map(lookup_x) if has_home.any() else None
    py = home.map(lookup_y) if has_home.any() else None
    ok = has_home & px.notna() & py.notna()
    dropped = int((~ok).sum())
    if dropped:
        LOG.warning("%d persons without a geocoded dwelling are omitted", dropped)

    persons = individuos[ok]
    return gpd.GeoDataFrame(
        {
            "individuo": persons["individuo"].to_numpy(),
            "cod_setor": persons["cod_setor"].to_numpy(),
            "sexo": persons["sexo"].to_numpy(),
            "idade": persons["idade"].to_numpy(),
            "cor": persons["cor"].to_numpy(),
            "alfabetizacao": persons["alfabetizacao"].to_numpy(),
            "tipo_domicilio": persons["tipo_domicilio"].to_numpy(),
        },
        geometry=gpd.points_from_xy(
            px[ok].to_numpy(dtype=float), py[ok].to_numpy(dtype=float)
        ),
        crs=domicilios.crs or "EPSG:4326",
    )


def save_geojson(
    domicilios: gpd.GeoDataFrame,
    individuos: pd.DataFrame,
    path: str | Path,
) -> tuple[Path, Path]:
    """Write ``<stem>.domicilios.geojson`` and ``<stem>.individuos.geojson``.

    Both files load directly into desktop GIS tools (QGIS, uMap, kepler.gl...).
    Returns the (dwellings, persons) paths.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    dom_path = path.with_suffix(".domicilios.geojson")
    ind_path = path.with_suffix(".individuos.geojson")

    dom = domicilios.copy()
    dom["lon"] = dom.geometry.x
    dom["lat"] = dom.geometry.y
    attrs = [c for c in dom.columns if c not in ("localizacao", "geometry", "lon", "lat")]
    out = gpd.GeoDataFrame(dom[attrs], geometry=dom.geometry, crs=dom.crs)
    out.to_file(dom_path, driver="GeoJSON")
    persons = persons_as_points(domicilios, individuos)
    persons.to_file(ind_path, driver="GeoJSON")
    LOG.info("Wrote %s (%d dwellings) and %s (%d persons)", dom_path, len(dom), ind_path, len(persons))
    return dom_path, ind_path


def _sample(n: int, cap: int, rng: np.random.Generator) -> np.ndarray:
    if n <= cap:
        return np.arange(n)
    return np.sort(rng.choice(n, size=cap, replace=False))


def save_html(
    domicilios: gpd.GeoDataFrame,
    individuos: pd.DataFrame,
    path: str | Path,
    max_persons: int = 50_000,
    max_dwellings: int = 150_000,
    title: str = "Synthetic population",
) -> Path:
    """Write a self-contained interactive map (single HTML file, Leaflet via CDN).

    Layers: dwellings (coloured by type) and persons (coloured by sex, sampled
    to ``max_persons``). Open the file in any browser; no server needed.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)  # fixed: the sampled preview must be stable

    lon = domicilios.geometry.x.to_numpy()
    lat = domicilios.geometry.y.to_numpy()
    dom_idx = _sample(len(domicilios), max_dwellings, rng)
    dom_features = []
    for i in dom_idx:
        if not (np.isfinite(lon[i]) and np.isfinite(lat[i])):
            continue
        r = domicilios.iloc[i]
        dom_features.append(
            {
                "lat": float(lat[i]),
                "lon": float(lon[i]),
                "c": TIPO_COLORS.get(r.get("tipo"), "#666666"),
                "p": _html.escape(
                    f"{r.get('tipo', '')} | {r.get('especie', '')} | setor {r.get('cod_setor', '')}"
                    f"<br>fonte: {r.get('fonte', '')} | moradores: {r.get('qtd_mrdrs', '')} "
                    f"({r.get('cls_mrdrs', '')})"
                ),
            }
        )

    persons = persons_as_points(domicilios, individuos)
    ind_idx = _sample(len(persons), max_persons, rng)
    plon = persons.geometry.x.to_numpy()
    plat = persons.geometry.y.to_numpy()
    ind_features = []
    for i in ind_idx:
        r = persons.iloc[i]
        ind_features.append(
            {
                "lat": float(plat[i]),
                "lon": float(plon[i]),
                "c": SEXO_COLORS.get(r.get("sexo"), "#666666"),
                "p": _html.escape(
                    f"indivíduo {r.get('individuo', '')} | {r.get('sexo', '')}, "
                    f"{r.get('idade', '')} anos<br>cor {r.get('cor', '')} | "
                    f"alfabetização {r.get('alfabetizacao', '')} | setor {r.get('cod_setor', '')}"
                ),
            }
        )

    sampled_note = ""
    if len(dom_features) < len(domicilios) or len(ind_features) < len(persons):
        sampled_note = (
            f"<em>amostra</em>: {len(dom_features)}/{len(domicilios)} domicílios, "
            f"{len(ind_features)}/{len(persons)} pessoas"
        )

    payload = json.dumps(
        {"dom": dom_features, "ind": ind_features},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    html_doc = _HTML_TEMPLATE.format(
        title=_html.escape(title),
        payload=payload,
        n_dom=len(domicilios),
        n_ind=len(individuos),
        note=sampled_note,
    )
    path.write_text(html_doc, encoding="utf-8")
    LOG.info(
        "Wrote interactive map %s (%d dwellings, %d persons shown)",
        path, len(dom_features), len(ind_features),
    )
    return path


_HTML_TEMPLATE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
  html, body, #map {{ height: 100%; margin: 0; }}
  #legend {{ position: absolute; bottom: 18px; right: 12px; z-index: 999;
    background: white; padding: 10px 14px; border-radius: 6px;
    box-shadow: 0 1px 6px rgba(0,0,0,.4); font: 13px/1.5 sans-serif; }}
  #legend .swatch {{ display: inline-block; width: 10px; height: 10px;
    border-radius: 50%; margin-right: 6px; }}
</style>
</head>
<body>
<div id="map"></div>
<div id="legend">
  <strong>{title}</strong><br>
  {n_dom} domicílios · {n_ind} indivíduos {note}<br>
  <span class="swatch" style="background:#1f77b4"></span> permanente
  <span class="swatch" style="background:#ff7f0e"></span> improvisado
  <span class="swatch" style="background:#9467bd"></span> coletivo<br>
  <span class="swatch" style="background:#4477aa"></span> homem
  <span class="swatch" style="background:#ee6677"></span> mulher
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const DATA = {payload};
const map = L.map('map');
const osm = L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',
  {{ attribution: '&copy; OpenStreetMap contributors', maxZoom: 19 }}).addTo(map);
const light = L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}.png',
  {{ attribution: '&copy; CARTO' }});
const bounds = [];

const domLayer = L.layerGroup(DATA.dom.map(d => {{
  bounds.push([d.lat, d.lon]);
  return L.circleMarker([d.lat, d.lon], {{
    radius: 4, color: d.c, fill: true, fillOpacity: .75, weight: 1,
  }}).bindPopup(d.p);
}}));
const indLayer = L.layerGroup(DATA.ind.map(d => {{
  return L.circleMarker([d.lat, d.lon], {{
    radius: 2.5, color: d.c, fill: true, fillOpacity: .6, weight: 0,
  }}).bindPopup(d.p);
}}));
indLayer.addTo(map);
domLayer.addTo(map);
L.control.layers({{'OSM': osm, 'Claro': light}}, {{
  'Domicílios': domLayer, 'Indivíduos': indLayer,
}}, {{ collapsed: false }}).addTo(map);
if (bounds.length) map.fitBounds(bounds, {{ padding: [24, 24], maxZoom: 16 }});
</script>
</body>
</html>
"""
