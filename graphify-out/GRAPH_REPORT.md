# Graph Report - synthetic-pop  (2026-12-08)

## Corpus Check
- 35 files · ~21,978 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 26 file(s) not represented in the graph (top: .ipynb 8, .zip 4, (none) 2)

## Summary
- 470 nodes · 937 edges · 20 communities (16 shown, 4 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 68 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9cf93628`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- old/old/source/stats.py
- old/old/source/geobase.py
- SpatialDatabaseManager
- numpy
- synthpop_br/__init__.py
- SpatialDatabaseManager
- aggregates.py
- FetchData
- individuals.py
- validate_population
- test_pipeline.py
- Input tables (CSV, separator `;`, sector codes normalized to strings)
- old/source/stats.py
- download.py
- pandas
- save_gpkg
- geopandas
- population_factory
- FetchData
- synthpop-br

## God Nodes (most connected - your core abstractions)
1. `SpatialDatabaseManager` - 25 edges
2. `SynthConfig` - 21 edges
3. `build_individuals()` - 20 edges
4. `SyntheticPopulation` - 20 edges
5. `build_dwellings()` - 19 edges
6. `save_html()` - 16 edges
7. `synthpop-br API reference` - 14 edges
8. `load_aggregates()` - 13 edges
9. `ValidationReport` - 13 edges
10. `validate_population()` - 13 edges

## Surprising Connections (you probably didn't know these)
- ``SynthConfig`` --references--> `SynthConfig`  [INFERRED]
  skills/synthpop-br/references/api.md → src/synthpop_br/config.py
- `Configuration knobs (`SynthConfig`)` --references--> `SynthConfig`  [INFERRED]
  skills/synthpop-br/SKILL.md → src/synthpop_br/config.py
- `Legacy shims (repo root)` --references--> `SynthConfig`  [INFERRED]
  skills/synthpop-br/references/api.md → src/synthpop_br/config.py
- `Top-level exports (`from synthpop_br import ...`)` --references--> `SynthConfig`  [INFERRED]
  skills/synthpop-br/references/api.md → src/synthpop_br/config.py
- ``SimulationStats`` --references--> `SimulationStats`  [INFERRED]
  skills/synthpop-br/references/api.md → src/synthpop_br/households.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **IBGE census data sources consumed by the algorithm** — readme_ibge, readme_dados_agregados, readme_malhas_setores, readme_cnefe [EXTRACTED 0.90]
- **Synthetic population generation and persistence flow** — readme_syntheticpopulation, readme_generate_population, readme_save_population, readme_spatialdatabasemanager [EXTRACTED 0.90]
- **Spatial database setup and validation operations** — readme_create_database, readme_create_tables, readme_validate_database, readme_check_tables [INFERRED 0.75]

## Communities (20 total, 4 thin omitted)

### Community 0 - "old/old/source/stats.py"
Cohesion: 0.15
Nodes (5): get_sidra_table(), list_agregados(), lista_periodos(), localidades_por_agregado(), metadados()

### Community 1 - "old/old/source/geobase.py"
Cohesion: 0.06
Nodes (8): contains(), GeoBase, get_full_pop_raster(), sample_random_people(), contains(), GeoBase, get_full_pop_raster(), sample_random_people()

### Community 2 - "SpatialDatabaseManager"
Cohesion: 0.11
Nodes (23): synthetic-pop Library, SpatialDatabaseManager.check_tables, CNEFE (Cadastro Nacional de Endereços para Fins Estatísticos), completademografia.ipynb, SpatialDatabaseManager.create_database, SpatialDatabaseManager.create_tables, Dados agregados (Censo 2022 aggregated tables), SpatialDatabaseManager.delete_uf_municipio (+15 more)

### Community 3 - "numpy"
Cohesion: 0.06
Nodes (20): SynthConfig, CnefeData, group_points_by_polygon(), points_in_polygon(), points_within(), RasterDensitySampler, assign_residents(), _assign_size_classes() (+12 more)

### Community 4 - "synthpop_br/__init__.py"
Cohesion: 0.10
Nodes (8): persons_as_points(), _sample(), save_geojson(), save_html(), test_persons_as_points(), test_save_geojson_roundtrip(), test_save_html_interactive(), test_save_html_sampling()

### Community 5 - "SpatialDatabaseManager"
Cohesion: 0.06
Nodes (16): Downloads (`synthpop_br.data.download`), Environment variables, Geometry helpers (`synthpop_br.geometry`), Imputation (`synthpop_br.imputation`), Legacy shims (repo root), Methods, `SimulationStats`, SpatiaLite (`synthpop_br.io.spatialite`) (+8 more)

### Community 6 - "aggregates.py"
Cohesion: 0.08
Nodes (18): Data loaders (`synthpop_br.data`), Top-level exports (`from synthpop_br import ...`), Aggregates, AggregateTable, AlfabetizacaoTables, _build_aggregate_table(), household_vars(), load_aggregates() (+10 more)

### Community 8 - "individuals.py"
Cohesion: 0.06
Nodes (19): adult_band_labels(), band_fe2(), _seq_vars(), build_individuals(), _apply(), _entries_for_blocks(), _labels_to_values(), _expand_raw() (+11 more)

### Community 9 - "validate_population"
Cohesion: 0.10
Nodes (11): `ValidationReport`, Configuration knobs (`SynthConfig`), Core workflow (90% of tasks), Deeper references, synthpop-br: synthetic populations from IBGE Census 2022, Validation checklist (run before delivering results), When to use, CheckResult (+3 more)

### Community 11 - "Input tables (CSV, separator `;`, sector codes normalized to strings)"
Cohesion: 0.14
Nodes (13): Alfabetização, CNEFE (per municipality), Coded values quick reference, Cor ou Raça (children), Data schemas: inputs, outputs, coded values, Demografia (raw IBGE V-codes; auto-completed if masked cells present), Domicílio (caracteristicas_domicilio1), Input tables (CSV, separator `;`, sector codes normalized to strings) (+5 more)

### Community 12 - "old/source/stats.py"
Cohesion: 0.18
Nodes (5): get_sidra_table(), list_agregados(), lista_periodos(), localidades_por_agregado(), metadados()

### Community 13 - "download.py"
Cohesion: 0.22
Nodes (3): download_file(), download_worldpop_raster(), get_sidra_table()

### Community 14 - "pandas"
Cohesion: 0.53
Nodes (6): Common tasks, _alfabetizacao_frame(), _cor_frame(), data_dir(), _demografia_frame(), _domicilio_frame()

### Community 15 - "save_gpkg"
Cohesion: 0.31
Nodes (3): save_gpkg(), save_parquet(), _write_layer()

### Community 16 - "geopandas"
Cohesion: 0.39
Nodes (4): test_legacy_spatialite_validation_error(), test_save_gpkg_roundtrip(), test_save_parquet_roundtrip(), test_save_spatialite()

### Community 17 - "population_factory"
Cohesion: 0.40
Nodes (3): pop(), population_factory(), factory()

## Knowledge Gaps
- **9 isolated node(s):** `synthpop-br`, `SpatialDatabaseManager.check_tables`, `completademografia.ipynb`, `SpatialDatabaseManager.create_database`, `SpatialDatabaseManager.create_tables` (+4 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 209 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SpatialDatabaseManager` connect `SpatialDatabaseManager` to `geopandas`, `numpy`, `synthpop_br/__init__.py`, `aggregates.py`?**
  _High betweenness centrality (0.100) - this node is a cross-community bridge._
- **Are the 6 inferred relationships involving `SpatialDatabaseManager` (e.g. with `Environment variables` and `Legacy shims (repo root)`) actually correct?**
  _`SpatialDatabaseManager` has 6 INFERRED edges - model-reasoned connections that need verification._
- **What connects `synthpop-br`, `SpatialDatabaseManager.check_tables`, `completademografia.ipynb` to the rest of the system?**
  _9 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `old/old/source/geobase.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05656565656565657 - nodes in this community are weakly interconnected._
- **Why does `SynthConfig` connect `numpy` to `synthpop_br/__init__.py`, `SpatialDatabaseManager`, `aggregates.py`, `individuals.py`, `validate_population`, `population_factory`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 10 inferred relationships involving `SynthConfig` (e.g. with `Legacy shims (repo root)` and ``SynthConfig``) actually correct?**
  _`SynthConfig` has 10 INFERRED edges - model-reasoned connections that need verification._
- **Should `SpatialDatabaseManager` be split into smaller, more focused modules?**
  _Cohesion score 0.11067193675889328 - nodes in this community are weakly interconnected._