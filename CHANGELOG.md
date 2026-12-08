# Changelog

## 0.1.0 — 2026-12-08

First release of **synthpop-br**: individual- and household-level synthetic
population generation for Brazil from IBGE Census 2022 data.

This release turns the dissertation prototype (preserved at tag
`diss_defense`) into an installable library.

### Highlights

- **Correctness**: zero silent population loss (reconciled dwelling assignment
  + `ValidationReport`); fixed no-op version checks, hard-coded SpatiaLite DLL
  path, blocking prompts, infinite recursion in point sampling, removed
  `shapely.vectorized` dependency, fragile sector-code handling; per-stage
  reproducible RNG.
- **Performance**: 241,620 persons across 2,000 tracts synthesized in ~2.4 s
  (vectorized person expansion, vectorized point-in-polygon, one-pass CNEFE
  grouping, bulk SpatiaLite inserts, O(n) resident assignment).
- **Algorithm**: marginals-preserving imputation for masked (`X`) cells,
  declining within-band age profiles, family matching for children,
  integrated goodness-of-fit validation (exact sex×age marginals per tract,
  dwelling totals, TVD).
- **Outputs**: GeoPackage (default), Parquet, GeoJSON pair (QGIS/uMap),
  self-contained interactive Leaflet HTML map, legacy SpatiaLite.
- **Extras**: SIDRA API + WorldPop raster downloaders; agent skill under
  `skills/synthpop-br/`.

### Compatibility

- Legacy imports `from SymPop import SyntheticPopulation` and
  `from SDM import SpatialDatabaseManager` keep working.
- `SyntheticPopulation(agg_demografia, agg_alfabetizacao, agg_cor,
  agg_domicilio).generate_population(municipio, malha, cnefe,
  seed).save_population(path, new_database)` call signatures preserved.

### Migration notes

- Python >= 3.10; geopandas >= 1.0; Shapely >= 2.0 (the old
  `shapely.vectorized` import no longer exists).
- SpatiaLite extension is auto-discovered (`SPATIALITE_LIBRARY_PATH` env var
  supported); no more hard-coded DLL paths.
