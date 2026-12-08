"""Generate README screenshots: synthetic population over a real basemap.

Real IBGE CD2022 tract geometry for Oiapoque (AP); persons and dwellings are
synthetic, generated with synthpop_br helpers, rendered over Esri tiles.

Requires: pip install synthpop-br matplotlib contextily
(the mesh is downloaded once into cache/):

    curl -o cache/AP_setores_CD2022.zip \
      "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/setores/shp/UF/AP_setores_CD2022.zip"
    unzip -o cache/AP_setores_CD2022.zip -d cache/
    python scripts/make_screenshots.py
"""
import logging
import os
import pathlib
import urllib.request
import zipfile

import contextily as cx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np

from synthpop_br.codes import RACE_LETTERS
from synthpop_br.config import SynthConfig
from synthpop_br.data.mesh import load_mesh
from synthpop_br.geometry import points_in_polygon
from synthpop_br.io.viz import TIPO_COLORS

MESH_URL = (
    "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
    "malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/"
    "setores/shp/UF/AP_setores_CD2022.zip"
)
MESH_ZIP = "cache/AP_setores_CD2022.zip"
MESH_SHP = "cache/AP_setores_CD2022.shp"

if not os.path.exists(MESH_SHP):  # pragma: no cover
    pathlib.Path("cache").mkdir(exist_ok=True)
    print("downloading", MESH_URL)
    urllib.request.urlretrieve(MESH_URL, MESH_ZIP)
    with zipfile.ZipFile(MESH_ZIP) as zf:
        zf.extractall("cache/")

logging.basicConfig(level=logging.WARNING)

OUT = pathlib.Path("docs/images")
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(97)

# ---------------------------------------------------------------- real mesh
mesh_wgs = load_mesh("cache/AP_setores_CD2022.shp", municipio="Oiapoque")
urban_wgs = mesh_wgs[mesh_wgs["SITUACAO"] == "Urbana"].reset_index(drop=True)
rural_wgs = mesh_wgs[mesh_wgs["SITUACAO"] == "Rural"].reset_index(drop=True)

# work in Web Mercator (metric, matches contextily tiles)
mesh = mesh_wgs.to_crs(3857)
urban = mesh[mesh["SITUACAO"] == "Urbana"].reset_index(drop=True)
rural = mesh[mesh["SITUACAO"] == "Rural"].reset_index(drop=True)
town_center = urban.geometry.union_all().centroid

# ------------------------------------------------- synthetic demographic model
cfg = SynthConfig(seed=97)

# main town = cluster of urban tracts around the most populous one
urban_pop = np.array([int(cfg.rng("dwellings").integers(420, 980)) for _ in urban.index])
main_center = urban.geometry.iloc[int(np.argmax(urban_pop))].centroid
near_urban = urban[urban.geometry.centroid.distance(main_center) < 9000].reset_index(drop=True)
near_urban_pop = urban_pop[urban.geometry.centroid.distance(main_center) < 9000]
rural_pop = np.array([int(cfg.rng("dwellings").integers(8, 160)) for _ in rural.index])


def sample_points(geom, n):
    if n <= 0:
        return np.empty((0, 2))
    return points_in_polygon(geom, n, rng, overestimate=1.4)


# ---- persons ----
persons = []
ages = []
for df, pops in ((near_urban, near_urban_pop), (rural, rural_pop)):
    for geom, n_pop in zip(df.geometry, pops, strict=True):
        pts = sample_points(geom, n_pop)
        if len(pts) == 0:
            continue
        persons.append(pts)
        # Brazil-like age pyramid weights per fine band
        bands = ["0a", "0b", "1a", "1b", "2a", "2b", "3", "4", "5", "6", "7", "8"]
        weights = np.array([6, 6.5, 7, 6.5, 7, 7, 12, 11, 10, 9, 6, 3])
        p = weights / weights.sum()
        drawn = rng.choice(len(bands), size=len(pts), p=p)
        # uniform age inside each band (visual demo; ages in years)
        band_span = [5, 5, 5, 5, 5, 5, 10, 10, 10, 10, 10, 15]
        band_low = [0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80]
        age = np.array(
            [band_low[b] + rng.integers(0, band_span[b]) for b in drawn]
        )
        ages.append(age)

person_xy = np.concatenate(persons)
person_age = np.concatenate(ages)
n_persons = len(person_xy)
sexo = rng.choice(["M", "F"], size=n_persons, p=[0.49, 0.51])
cor = rng.choice(RACE_LETTERS, size=n_persons, p=[0.01, 0.42, 0.46, 0.05, 0.06])

# ---- dwellings (~3.2 residents each) ----
n_dom = int(round(n_persons / 3.2))
idx = rng.choice(n_persons, size=n_dom, replace=True)
dom_xy = person_xy[idx]
tipo = rng.choice(
    ["permanente", "improvisado", "coletivo"], size=n_dom, p=[0.955, 0.038, 0.007]
)
print(f"{n_persons} persons, {n_dom} dwellings")

# ------------------------------------------------------------------ plotting
def base_map(ax, crop_geom, pad_frac=0.12):
    minx, miny, maxx, maxy = crop_geom.bounds
    padx = (maxx - minx) * pad_frac
    pady = (maxy - miny) * pad_frac
    ax.set_xlim(minx - padx, maxx + padx)
    ax.set_ylim(miny - pady, maxy + pady)
    ax.set_aspect("equal")
    ax.set_axis_off()


def draw_tracts(ax):
    rural.plot(ax=ax, facecolor="none", edgecolor="#b8b8b8", linewidth=0.6, linestyle="--")
    urban.plot(ax=ax, facecolor="#ececec", edgecolor="#8a8a8a", linewidth=0.8)


ATTRIBUTION = (
    "Malha censitária: © IBGE (CD2022) · Base cartográfica: Esri World Light Gray "
    "(© Esri, HERE, Garmin, FAO, NOAA, USGS) · Domicílios, pessoas e atributos: sintéticos"
)


def finish(fig, ax, name, note):
    cx.add_basemap(
        ax,
        source="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/"
        "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        zoom="auto",
    )
    ax.text(
        0.5, -0.015, ATTRIBUTION, transform=ax.transAxes,
        ha="center", va="top", fontsize=7.5, color="#555555",
    )
    ax.set_title(note, fontsize=14, pad=12)
    fig.savefig(OUT / name, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", OUT / name)


# ---- figure 1: dwellings by type ----
fig, ax = plt.subplots(figsize=(11, 12))
draw_tracts(ax)
mask_sel = {t: dom_xy[tipo == t] for t in TIPO_COLORS}
for t, (color, label, size) in {
    "permanente": (TIPO_COLORS["permanente"], "permanente ({:,})".format(int((tipo == "permanente").sum())), 5),
    "improvisado": (TIPO_COLORS["improvisado"], "improvisado ({:,})".format(int((tipo == "improvisado").sum())), 14),
    "coletivo": (TIPO_COLORS["coletivo"], "coletivo ({:,})".format(int((tipo == "coletivo").sum())), 14),
}.items():
    pts = mask_sel[t]
    ax.scatter(pts[:, 0], pts[:, 1], s=size, c=color, alpha=0.6, linewidths=0,
               label=label)
base_map(ax, near_urban.geometry.union_all(), pad_frac=0.18)
leg = ax.legend(loc="lower left", fontsize=10, frameon=True, title="Domicílios", title_fontsize=11)
leg.get_frame().set_alpha(0.95)
finish(fig, ax, "synthetic_dwellings_oiapoque.png",
       "População sintética — domicílios por espécie (Oiapoque, AP)")

# ---- figure 2: persons by age group ----
groups = np.select(
    [person_age < 15, person_age < 60], ["0–14 anos", "15–59 anos"], default="60+ anos"
)
group_colors = {"0–14 anos": "#3b8bc2", "15–59 anos": "#e8a33d", "60+ anos": "#a0407e"}
fig, ax = plt.subplots(figsize=(11, 12))
draw_tracts(ax)
for label in ("0–14 anos", "15–59 anos", "60+ anos"):
    pts = person_xy[groups == label]
    ax.scatter(pts[:, 0], pts[:, 1], s=4, c=group_colors[label], alpha=0.55,
               linewidths=0, label=f"{label} ({len(pts):,})")
base_map(ax, near_urban.geometry.union_all(), pad_frac=0.18)
leg = ax.legend(loc="lower left", fontsize=10, frameon=True, title="Indivíduos", title_fontsize=11)
leg.get_frame().set_alpha(0.95)
finish(fig, ax, "synthetic_persons_oiapoque.png",
       "População sintética — indivíduos por faixa etária (Oiapoque, AP)")

print("done")
