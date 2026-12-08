# Graph Report - synthetic-pop  (2026-12-08)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 156 nodes · 236 edges · 8 communities (4 shown, 4 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 17 edges (avg confidence: 0.81)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9cf93628`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- old/old/source/stats.py
- old/old/source/geobase.py
- SpatialDatabaseManager
- SpatialDatabaseManager
- SymPop.py
- GeoBase
- GeoBase
- FetchData

## God Nodes (most connected - your core abstractions)
1. `SpatialDatabaseManager` - 15 edges
2. `GeoBase` - 11 edges
3. `GeoBase` - 11 edges
4. `SpatialDatabaseManager` - 10 edges
5. `SyntheticPopulation` - 8 edges
6. `SyntheticPopulation.generate_population` - 6 edges
7. `FetchData` - 5 edges
8. `FetchData` - 5 edges
9. `get_full_pop_raster()` - 5 edges
10. `get_full_pop_raster()` - 5 edges

## Surprising Connections (you probably didn't know these)
- `synthetic-pop Library` --semantically_similar_to--> `SyntheticPopulation`  [INFERRED] [semantically similar]
  old/README.md → README.md
- `synthetic-pop Library` --conceptually_related_to--> `IBGE`  [INFERRED]
  old/README.md → README.md
- `SyntheticPopulation` --uses--> `SpatialDatabaseManager`  [INFERRED]
  SymPop.py → SDM.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **IBGE census data sources consumed by the algorithm** — readme_ibge, readme_dados_agregados, readme_malhas_setores, readme_cnefe [EXTRACTED 0.90]
- **Synthetic population generation and persistence flow** — readme_syntheticpopulation, readme_generate_population, readme_save_population, readme_spatialdatabasemanager [EXTRACTED 0.90]
- **Spatial database setup and validation operations** — readme_create_database, readme_create_tables, readme_validate_database, readme_check_tables [INFERRED 0.75]

## Communities (8 total, 4 thin omitted)

### Community 0 - "old/old/source/stats.py"
Cohesion: 0.09
Nodes (11): get_sidra_table(), list_agregados(), lista_periodos(), localidades_por_agregado(), metadados(), FetchData, get_sidra_table(), list_agregados() (+3 more)

### Community 1 - "old/old/source/geobase.py"
Cohesion: 0.15
Nodes (6): contains(), get_full_pop_raster(), sample_random_people(), contains(), get_full_pop_raster(), sample_random_people()

### Community 2 - "SpatialDatabaseManager"
Cohesion: 0.11
Nodes (23): synthetic-pop Library, SpatialDatabaseManager.check_tables, CNEFE (Cadastro Nacional de Endereços para Fins Estatísticos), completademografia.ipynb, SpatialDatabaseManager.create_database, SpatialDatabaseManager.create_tables, Dados agregados (Censo 2022 aggregated tables), SpatialDatabaseManager.delete_uf_municipio (+15 more)

### Community 4 - "SymPop.py"
Cohesion: 0.15
Nodes (3): define_geo_points(), get_age(), SyntheticPopulation

## Knowledge Gaps
- **8 isolated node(s):** `SpatialDatabaseManager.check_tables`, `completademografia.ipynb`, `SpatialDatabaseManager.create_database`, `SpatialDatabaseManager.create_tables`, `SpatialDatabaseManager.delete_uf_municipio` (+3 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 62 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SpatialDatabaseManager` connect `SpatialDatabaseManager` to `SymPop.py`?**
  _High betweenness centrality (0.190) - this node is a cross-community bridge._
- **What connects `SpatialDatabaseManager.check_tables`, `completademografia.ipynb`, `SpatialDatabaseManager.create_database` to the rest of the system?**
  _8 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `old/old/source/stats.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09090909090909091 - nodes in this community are weakly interconnected._
- **Why does `GeoBase` connect `GeoBase` to `old/old/source/geobase.py`?**
  _High betweenness centrality (0.127) - this node is a cross-community bridge._
- **Should `SpatialDatabaseManager` be split into smaller, more focused modules?**
  _Cohesion score 0.11067193675889328 - nodes in this community are weakly interconnected._
- **Why does `GeoBase` connect `GeoBase` to `old/old/source/geobase.py`?**
  _High betweenness centrality (0.127) - this node is a cross-community bridge._