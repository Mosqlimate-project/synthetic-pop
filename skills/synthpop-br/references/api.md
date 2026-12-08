# synthpop-br API reference

Package: `synthpop_br` (pip name `synthpop-br`), version 0.1.0. Python >= 3.10.
Dependencies: numpy, pandas, geopandas>=1.0, shapely>=2.0, pyarrow, tqdm, requests.
Optional extra `worldpop` adds rasterio.

## Top-level exports (`from synthpop_br import ...`)

`SyntheticPopulation`, `SynthConfig`, `SimulationStats`, `ValidationReport`,
`validate_population`, `load_aggregates`, `load_cnefe`, `load_mesh`,
`SpatialDatabaseManager`, `__version__`.

## `SyntheticPopulation`

```python
SyntheticPopulation(
    agg_demografia: str|Path,      # demografia aggregate CSV (raw or completed)
    agg_alfabetizacao: str|Path,   # alfabetizacao aggregate CSV
    agg_cor: str|Path,             # cor_ou_raca aggregate CSV
    agg_domicilio: str|Path,       # characteristics_domicilio1 CSV
    config: SynthConfig | None = None,
)
```

Attributes after construction (legacy-compatible names kept):
`agg_demografia`, `agg_alfabetizacao`, `agg_cor`, `agg_domicilio` (normalized frames).

### Methods

- `generate_population(municipio: str, malha: str, cnefe: str, seed: int | None = None) -> Self`
  Orchestrates: mesh load -> person synthesis -> dwelling synthesis -> resident assignment ->
  finalization. Sets `individuos`, `domicilios`, `simulados_df`, `setores`, `CNEFE`,
  `sector_data`, `stats`. `seed` overrides `config.seed` for this run.
- `validate() -> ValidationReport` — must be called after generation; stores `pop.report`.
- `save_population(databasePath, new_database=True, format=None) -> str | tuple[str, str]`
  Formats: `"gpkg"` (single file, layers `domicilios` spatial + `individuos` attributes),
  `"parquet"` / `"geojson"` (each returns `(dwellings_path, persons_path)`), `"html"`
  (self-contained interactive Leaflet map; returns path), `"spatialite"` (returns path).
  Extension inference: `.gpkg`->gpkg, `.geoparquet`/`.parquet`->parquet,
  `.geojson`->geojson, `.html`->html, anything else -> spatialite (legacy default). `new_database=True` recreates tables (spatialite only).

## `SynthConfig`

Dataclass; see table in `SKILL.md`. Additional members:
- `stage_rngs(refresh=False) -> dict[str, Generator]` — one RNG per stage
  (`individuals`, `dwellings`, `residents`, `geometry`), spawned via `SeedSequence`.
- `rng(stage) -> Generator`.

## `ValidationReport`

- `checks: list[CheckResult]` (each has `name`, `ok`, `detail`).
- `.ok: bool` (all checks pass), `str(report)` renders `[PASS]/[FAIL]` lines.
- Produced by `validate_population(domicilios, individuos, sector_data)` (module function).

## `SimulationStats`

`persons`, `dwellings`, `reconciled_tipo`, `reconciled_home`, `overflow_assignments`,
`homeless_persons`.

## Data loaders (`synthpop_br.data`)

- `load_aggregates(demografia, alfabetizacao, cor, domicilio) -> Aggregates`
- `load_demografia(path) -> AggregateTable` — auto-detects raw IBGE files (V-coded) and runs
  `complete_demografia` first.
- `load_alfabetizacao(path) -> AlfabetizacaoTables` (`.adult_race`, `.literacy`).
- `load_cor(path) -> AggregateTable`.
- `load_domicilio(path) -> DataFrame` — legacy cleaning: all-masked rows dropped, `X` -> 1,
  counts int; `COD_setor` column of normalized strings.
- `AggregateTable` — `.codes` (Series[str]), `.counts` (int frame), `.masked` (bool frame),
  `.aligned_to(codes) -> (counts, masked)` aligned to any code order.
- `load_mesh(path, municipio=None) -> GeoDataFrame` — keeps `CD_SETOR, SITUACAO, NM_UF,
  NM_MUN, NM_DIST, NM_SUBDIST, NM_BAIRRO, NM_AGLOM, NM_RGINT, geometry`.
- `load_cnefe(path) -> CnefeData` — arrays `codes` (legacy trailing-char stripped),
  `endereco`, `especie` (1 particular / 2 collective), `tipo_especie` (101 casa, 102 vila,
  103 ap), `localidade`, `x`, `y`; `positions_by_sector()` groups once.

## Imputation (`synthpop_br.imputation`)

- `complete_demografia(df_raw) -> DataFrame` — fills masked (`X`) cells preserving all
  published marginals; renames V-codes to semantic names; returns int frame with `COD_setor`.

## Geometry helpers (`synthpop_br.geometry`)

- `points_in_polygon(polygon, n, rng, overestimate=1.3, max_rounds=25) -> ndarray (n,2)`
- `points_within(xs, ys, polygon) -> indices`
- `group_points_by_polygon(xs, ys, polygons) -> {poly_pos: point_indices}`
- `RasterDensitySampler(raster_path).sample(polygon, n, rng, cfg) -> ndarray (n,2)`

## Visualization (`synthpop_br.io.viz`, also exported at top level)

- `persons_as_points(domicilios, individuos) -> GeoDataFrame` — persons as points at their
  dwelling (EPSG:4326); persons without a geocoded dwelling are omitted with a warning.
- `save_geojson(domicilios, individuos, path) -> (dwellings_path, persons_path)` — writes
  `<stem>.domicilios.geojson` (with `lon`/`lat` attributes) and `<stem>.individuos.geojson`;
  loads in QGIS, uMap, kepler.gl, geojson.io.
- `save_html(domicilios, individuos, path, max_persons=50_000, max_dwellings=150_000,
  title="Synthetic population") -> Path` — single interactive Leaflet HTML; dwellings
  coloured by type, persons by sex, popups, layer control, stable downsampling when above
  the caps (legend notes "amostra").

## Downloads (`synthpop_br.data.download`)

- `get_sidra_table(table_id, territorial_level, geocode="all", period=None, variables=None,
  classification=None, categories=None) -> DataFrame` (SIDRA JSON API).
- `download_file(url, destination, overwrite=False) -> Path` (cached).
- `download_worldpop_raster(destination="cache/bra_ppp_2020_1km.tif") -> Path`.

## SpatiaLite (`synthpop_br.io.spatialite`)

`SpatialDatabaseManager(db_path, spatialite_path=None)` — context manager.
Extension discovery order: explicit arg, env `SPATIALITE_LIBRARY_PATH`, plain
`mod_spatialite`/`libmod_spatialite`, known conda/system paths. Legacy env var
`SPATIALITE_DLL` still honoured.

Methods: `create_database()`, `validate_database() -> bool`, `check_tables() -> dict`
(per-table `exists/valid/errors`; bool wrapper `tables_ok()`), `create_tables(force=False)`,
`insert_domicilios(gdf) -> int` (bulk, single transaction), `insert_individuos(df) -> int`,
`delete_uf_municipio(uf=None, municipio=None, confirm=False) -> int` (exactly one selector;
`confirm=True` prompts interactively).

## Legacy shims (repo root)

- `SymPop.py` re-exports `SyntheticPopulation`, `SynthConfig`.
- `SDM.py` re-exports `SpatialDatabaseManager`.

## Environment variables

- `SPATIALITE_LIBRARY_PATH` — explicit SpatiaLite extension path (preferred).
- `SPATIALITE_DLL` — legacy alias honoured by `SpatialDatabaseManager`.
