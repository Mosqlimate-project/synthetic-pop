---
name: synthpop-br
description: Generate individual- and household-level synthetic populations for Brazilian municipalities from IBGE Census 2022 data using the synthpop-br library. Use when the user asks to create/synthesize a synthetic population, work with IBGE aggregate tables, CNEFE address files or census-tract meshes, run/extend this repo's pipeline, or debug population-generation results (marginals, reproducibility, output formats).
---

# synthpop-br: synthetic populations from IBGE Census 2022

## When to use

- Generate a synthetic population (persons + dwellings) for one or more Brazilian municipalities.
- Work with the repo's inputs: 4 aggregate CSVs, a state census-tract mesh, a municipality CNEFE file.
- Validate generated populations against census marginals or export them (GeoPackage / Parquet / SpatiaLite).

## Core workflow (90% of tasks)

```python
from synthpop_br import SyntheticPopulation, SynthConfig

pop = SyntheticPopulation(
    agg_demografia="Agregados_por_setores_demografia_BR.csv",   # raw (with X cells) or completed
    agg_alfabetizacao="Agregados_por_setores_alfabetizacao_BR.csv",
    agg_cor="Agregados_por_setores_cor_ou_raca_BR.csv",
    agg_domicilio="Agregados_por_setores_caracteristicas_domicilio1_BR.csv",
    config=SynthConfig(seed=97),
)
pop.generate_population("Oiapoque", "AP_setores_CD2022.shp", "1600501_OIAPOQUE.csv")
print(pop.validate())          # census-consistency report (must PASS)
pop.save_population("oiapoque.gpkg")   # or format="parquet" / "spatialite"
```

Key facts an agent must know:

1. **Inputs** (semicolon-separated CSVs from IBGE; national aggregate tables may be used whole):
   - `demografia` may be *raw* (masked `X` cells): marginals-preserving imputation runs automatically.
   - `malha` is the **state-level** mesh; `municipio` must match its `NM_MUN` attribute exactly.
   - `cnefe` is the per-municipality address CSV.
2. **Outputs**: `pop.domicilios` (GeoDataFrame, EPSG:4326 points), `pop.individuos` (DataFrame),
   `pop.simulados_df` (simulated coordinates), `pop.stats` (reconciliation bookkeeping),
   `pop.validate()` -> `ValidationReport` (`.ok`, `str(report)`).
3. **Determinism**: same `seed` + same inputs => identical population. RNGs are spawned per
   pipeline stage from `SynthConfig.seed`.
4. **Zero population loss**: with `reconcile_population=True` (default) every person gets a
   dwelling; residual inconsistencies are counted in `pop.stats`, never silently dropped.
5. **Formats** (extension inference, or explicit `format=`):
   - `.gpkg` — single GeoPackage, layers `domicilios` (spatial) + `individuos` (attributes);
     opens directly in QGIS;
   - `.geojson` — GeoJSON **pair** (`<stem>.domicilios.geojson` + `<stem>.individuos.geojson`,
     persons as points at their dwelling) for QGIS, uMap, kepler.gl, geojson.io;
   - `.html` — **self-contained interactive Leaflet map** (dwellings coloured by type, persons
     by sex, popups, layer control); opens in any browser, no server needed; tune density with
     `max_persons`/`max_dwellings` (default 50k/150k, stable sampling);
   - `.parquet` — GeoParquet + Parquet pair;
   - anything else — SpatiaLite (legacy default; needs the extension installed or
     `SPATIALITE_LIBRARY_PATH` set).
6. **Legacy shims**: `from SymPop import SyntheticPopulation` and
   `from SDM import SpatialDatabaseManager` still work (import from the new package).

## Configuration knobs (`SynthConfig`)

| Field | Default | Meaning |
|---|---|---|
| `seed` | `97` | master seed (per-stage `SeedSequence` spawning) |
| `age_profile` | `"declining"` | within-band ages; `"uniform"` = legacy |
| `dwelling_placement` | `"uniform"` | `"worldpop"` weights simulated dwellings by a population raster (needs `pip install .[worldpop]` + `worldpop_raster` path) |
| `family_matching` | `True` | children prefer dwellings whose first resident is 25-59 |
| `reconcile_population` | `True` | guarantee everyone is housed |
| `overestimate` | `1.3` | rejection-sampling batch factor |

## Validation checklist (run before delivering results)

`pop.validate()` must report PASS on:

- `sex_age_marginals` — per-tract person counts match the census exactly;
- `dwelling_totals` — dwelling counts per tract/type match the aggregate table;
- `no_homeless_persons` — every person has `id_domicilio`;
- `dwellings_geocoded` — every dwelling has geometry.

If a check fails, suspect **input data inconsistencies** (aggregate tables disagreeing with
each other or with the mesh), not the algorithm; the log records every reconciliation.

## Common tasks

- **Visualize the population**: `pop.save_population("out.html")` (interactive browser map) or
  `pop.save_population("out.geojson")` (pair of GeoJSON files for QGIS/uMap/kepler.gl). For
  desktop GIS the GeoPackage also loads directly. Persons export as points at their dwelling
  via `persons_as_points(domicilios, individuos)`. Lower `max_persons`/`max_dwellings` if the
  HTML gets heavy.
- **Many municipalities**: loop `generate_population` + `save_population` per municipality;
  each run is independent, so parallelize with `joblib`. For SpatiaLite, pass
  `new_database=False` after the first insert.
- **Raw demografia imputation only**: `from synthpop_br.imputation import complete_demografia`.
- **SIDRA API / WorldPop raster**: `from synthpop_br.data.download import get_sidra_table, download_worldpop_raster`.
- **Build synthetic test data**: reuse the fixture builders in `tests/conftest.py`
  (`_demografia_frame`, `_alfabetizacao_frame`, `_cor_frame`, `_domicilio_frame`, `CNEFE_ROWS`)
  — they generate a tiny internally consistent municipality used by the test suite.
- **Run the tests**: `.venv/bin/python -m pytest -q` (no IBGE data needed).
- **After editing code in this repo**: run `graphify update .` (repo convention, AST-only) and
  `ruff check src/ tests/`.

## Deeper references

- `references/api.md` — full API: classes, methods, loaders, SpatiaLite manager, shims.
- `references/data-schema.md` — input variable codes (V-numbers), output table schemas,
  coded value dictionaries (race letters, size classes, dwelling types/species).

Read these when you need exact column names, variable codes or method signatures; the summaries
above are sufficient for standard generation runs.
