# synthpop-br — Geração de Populações Sintéticas / Synthetic Population Generator

[![CI](https://github.com/Mosqlimate-project/synthetic-pop/actions/workflows/ci.yml/badge.svg)](https://github.com/Mosqlimate-project/synthetic-pop/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/synthpop-br)](https://pypi.org/project/synthpop-br/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[PT-BR](#português) | [English](#english)

---

## Exemplos visuais / Visual examples

![Domicílios sintéticos em Oiapoque (AP)](docs/images/synthetic_dwellings_oiapoque.png)

![Indivíduos sintéticos em Oiapoque (AP)](docs/images/synthetic_persons_oiapoque.png)

*Exemplo ilustrativo: população sintética sobre as malhas censitárias reais de
Oiapoque (AP). Geometria © IBGE (CD2022); base cartográfica Esri World Light
Gray (© Esri, HERE, Garmin, FAO, NOAA, USGS); pessoas, domicílios e atributos
são sintéticos (dados fictícios). Reproduza com `scripts/make_screenshots.py`.*

*Illustrative example: synthetic population over the real census-tract mesh of
Oiapoque (AP). Geometry © IBGE (CD2022); basemap Esri World Light Gray
(© Esri, HERE, Garmin, FAO, NOAA, USGS); persons, dwellings and attributes are
synthetic (fictional data). Reproduce with `scripts/make_screenshots.py`.*

---

## Português

Biblioteca Python para geração de populações sintéticas em nível de
indivíduo e domicílio, a partir dos dados do **Censo 2022 do IBGE**:
tabelas de agregados por setores censitários, malhas dos setores e o
Cadastro Nacional de Endereços para Fins Estatísticos (**CNEFE**).

Este pacote é a continuação do código desenvolvido na dissertação
(estado original: tag `diss_defense`), reorganizado como biblioteca
instalável, com correções de corretude, grandes otimizações de desempenho
e melhorias no algoritmo.

### Instalação

```bash
pip install .            # núcleo
pip install .[worldpop]  # amostragem de domicílios por densidade (WorldPop)
```

A saída padrão é um **GeoPackage** (sem dependências de sistema). Para
persistir em **SpatiaLite**, instale a extensão separadamente
(ex.: `apt install libsqlite3-mod-spatialite` ou
`conda install -c conda-forge libspatialite`) ou defina a variável de
ambiente `SPATIALITE_LIBRARY_PATH`.

### Dados necessários

| Dado | Conteúdo | Origem |
|---|---|---|
| Agregados — Demografia | `Agregados_por_setores_demografia_BR.csv` | [Downloads de agregados do Censo 2022](https://www.ibge.gov.br/estatisticas/downloads-estatisticas.html) |
| Agregados — Alfabetização | `Agregados_por_setores_alfabetizacao_BR.csv` | idem |
| Agregados — Cor ou Raça | `Agregados_por_setores_cor_ou_raca_BR.csv` | idem |
| Agregados — Domicílio | `Agregados_por_setores_caracteristicas_domicilio1_BR.csv` | idem |
| Malha dos setores | `UF_setores_CD2022.shp` (por estado) | [Malhas territoriais do IBGE](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/) |
| CNEFE | `<cod_municipio>_<MUNICIPIO>.csv` (por município) | [Censo Demográfico 2022](https://www.ibge.gov.br/estatisticas/sociais/populacao/22827-censo-demografico-2022.html) |

Observações:

* A tabela de **Demografia** pode ser usada **crua** (com células mascaradas
  `X`): a imputação com preservação de marginais é executada automaticamente
  (a lógica do antigo `completademografia.ipynb`, agora em
  `synthpop_br.imputation.complete_demografia`).
* A biblioteca também expõe acesso à API **SIDRA** do IBGE
  (`synthpop_br.data.download.get_sidra_table`) e o download do raster
  WorldPop (`download_worldpop_raster`).

### Uso

```python
from synthpop_br import SyntheticPopulation, SynthConfig

config = SynthConfig(
    seed=97,                    # mesma semente => mesma população
    age_profile="declining",    # distribuição de idades dentro das faixas
    family_matching=True,       # crianças alocadas em domicílios com adultos
    reconcile_population=True,  # nenhuma pessoa é descartada
    # dwelling_placement="worldpop",
    # worldpop_raster="cache/bra_ppp_2020_1km.tif",
)

pop = SyntheticPopulation(
    agg_demografia="Agregados_por_setores_demografia_BR.csv",      # crua ou tratada
    agg_alfabetizacao="Agregados_por_setores_alfabetizacao_BR.csv",
    agg_cor="Agregados_por_setores_cor_ou_raca_BR.csv",
    agg_domicilio="Agregados_por_setores_caracteristicas_domicilio1_BR.csv",
    config=config,
)

pop.generate_population("Oiapoque", "AP_setores_CD2022.shp", "1600501_OIAPOQUE.csv")

relatorio = pop.validate()   # marginais sexo×idade exatas por setor, etc.
print(relatorio)

pop.save_population("oiapoque.gpkg")                 # GeoPackage (domicilios + individuos)
pop.save_population("oiapoque.db", format="spatialite", new_database=True)
```

### Visualização

```python
pop.save_population("oiapoque.html")    # mapa interativo (arquivo único, abre no navegador)
pop.save_population("oiapoque.geojson") # par GeoJSON (domicilios + individuos como pontos)
```

* O **HTML** é autossuficiente (Leaflet via CDN): domicílios coloridos por
  tipo, indivíduos por sexo, com popups, controle de camadas e amostragem
  automática para populações grandes (`max_persons`/`max_dwellings`).
* O **GeoPackage** abre diretamente no **QGIS** (camada espacial `domicilios`
  + tabela `individuos`); os **GeoJSON** também carregam no QGIS, uMap,
  kepler.gl e afins — indivíduos são exportados como pontos na posição do seu
  domicílio.

Para múltiplos municípios, chame `generate_population` e `save_population`
em sequência (com `new_database=False` no SpatiaLite a partir do segundo).
Cada município gera IDs independentes; use `joblib`/`multiprocessing` para
paralelizar entre municípios.

### O que mudou em relação à dissertação

**Corretude**

* Correção do bug de *perda silenciosa de população*: pessoas sem domicílio
  eram descartadas (`dropna`); agora a alocação é reconciliada e qualquer
  resíduo é reportado (`ValidationReport`).
* Correções em `SDM.py`: comparação de versão sem efeito, caminho de DLL
  fixado no Windows, `input()` bloqueante, `check_tables` com tipo de retorno
  inconsistente.
* Correção de `define_geo_points` (recursão infinita em polígonos pequenos,
  variável morta) e do import removido no Shapely 2 (`shapely.vectorized`).
* Códigos de setor tratados como *strings* normalizadas em todo o pipeline
  (o código antigo convertia para `int` e fatiava caracteres finais).
* Reprodutibilidade com `numpy.random.Generator` + `SeedSequence` por etapa
  (o código antigo usava a semente global).

**Desempenho**

| Ponte quente (código antigo) | Estratégia nova |
|---|---|
| Varredura booleana da tabela de pessoas por setor (O(setores×pessoas)) | expansão `np.repeat` + índices de grupo pré-computados |
| `apply` linha a linha para ponto-em-polígono (CNEFE) | `shapely.contains_xy` / `STRtree` vetorizados |
| CNEFE re-varrido 4–5× por setor | agrupado por setor **uma** vez |
| `UPDATE` de geometria linha a linha no SpatiaLite | `executemany` em transação única |
| CSVs nacionais inteiros em memória | carregamento alinhado à malha por código de setor |

Resultado medido: município sintético com **2.000 setores e 242 mil pessoas**
gerado, validado e exportado em poucos segundos (o código da dissertação
levava minutos-horas para o mesmo volume, por causa das varreduras
O(setores×pessoas)).

**Melhorias no algoritmo**

1. **Imputação com preservação de marginais** para células mascaradas (`X`)
   em todas as tabelas (antes: substituições ad-hoc `X→1/2` dispersas).
2. **Idades dentro da faixa** com pesos decrescentes (pirâmide etária realista;
   mantém a cauda exponencial do 80+ do código original).
3. **Acoplamento domicílio–pessoas**: crianças preferem domicílios com
   morador primário em idade típica de pais (25–59); pontos de extensão para
   modelos hierárquicos/IPU com microrreferências nacionais.
4. **Validação integrada**: contagens sexo×idade por setor idênticas ao censo,
   totais de domicílios por tipo, distância de variação total (TVD) da
   pirâmide etária — tudo num `ValidationReport`.
5. **Posicionamento espacial** opcional por densidade populacional (WorldPop)
   em vez de uniforme no polígono.

### Compatibilidade

Os módulos antigos continuam funcionando como *shims*:
`from SymPop import SyntheticPopulation` e
`from SDM import SpatialDatabaseManager` importam do novo pacote.

### Desenvolvimento

```bash
pip install -e .[dev]
pytest            # suíte completa, sem necessidade de dados do IBGE
ruff check .
graphify update . # reconstrói o grafo de conhecimento (graphify-out/)
```

#### Skill para agentes

`skills/synthpop-br/` contém uma *skill* no formato padrão (`SKILL.md` +
referências) para que agentes de código saibam usar a biblioteca: fluxo
completo, parâmetros de configuração, esquemas de dados e de saída, checklist
de validação e soluções para problemas comuns. Aponte seu agente para essa
pasta ou instale-a na plataforma que preferir.

---

## English

A Python library for individual- and household-level **synthetic population
generation for Brazil**, built on **IBGE Census 2022** data: census-tract
aggregate tables, tract meshes and the CNEFE address register.

Continuation of the MSc dissertation code (original state preserved at tag
`diss_defense`), rebuilt as an installable package with correctness fixes,
major performance optimizations and algorithm improvements.

### Install

```bash
pip install .            # core
pip install .[worldpop]  # WorldPop density-weighted dwelling placement
```

Default output is a self-contained **GeoPackage** (no system dependencies).
For **SpatiaLite** output install the extension separately (e.g.
`apt install libsqlite3-mod-spatialite`, `conda install -c conda-forge
libspatialite`) or point `SPATIALITE_LIBRARY_PATH` at it.

### Required data

| Data | File | Source |
|---|---|---|
| Aggregates — Demografia | `Agregados_por_setores_demografia_BR.csv` | [Census 2022 aggregates](https://www.ibge.gov.br/estatisticas/downloads-estatisticas.html) |
| Aggregates — Alfabetização | `Agregados_por_setores_alfabetizacao_BR.csv` | same |
| Aggregates — Cor ou Raça | `Agregados_por_setores_cor_ou_raca_BR.csv` | same |
| Aggregates — Domicílio | `Agregados_por_setores_caracteristicas_domicilio1_BR.csv` | same |
| Tract mesh | `UF_setores_CD2022.shp` (one per state) | [IBGE territorial meshes](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/) |
| CNEFE | `<municipality_code>_<NAME>.csv` | [Census 2022 downloads](https://www.ibge.gov.br/estatisticas/sociais/populacao/22827-censo-demografico-2022.html) |

The **Demografia** table can be used *raw* (with masked `X` cells): marginals
-preserving imputation runs automatically.

### Quickstart

```python
from synthpop_br import SyntheticPopulation, SynthConfig

pop = SyntheticPopulation(
    agg_demografia="Agregados_por_setores_demografia_BR.csv",
    agg_alfabetizacao="Agregados_por_setores_alfabetizacao_BR.csv",
    agg_cor="Agregados_por_setores_cor_ou_raca_BR.csv",
    agg_domicilio="Agregados_por_setores_caracteristicas_domicilio1_BR.csv",
    config=SynthConfig(seed=97),
)
pop.generate_population("Oiapoque", "AP_setores_CD2022.shp", "1600501_OIAPOQUE.csv")
print(pop.validate())
pop.save_population("oiapoque.gpkg")   # or format="parquet" / "geojson" / "html" / "spatialite"
```

### Visualisation

```python
pop.save_population("oiapoque.html")    # self-contained interactive map (opens in a browser)
pop.save_population("oiapoque.geojson") # GeoJSON pair (dwellings + persons as points)
```

* The **HTML** is a single file (Leaflet via CDN): dwellings coloured by type,
  persons by sex, with popups, layer control and automatic sampling for large
  populations (`max_persons` / `max_dwellings`).
* The **GeoPackage** opens directly in **QGIS** (spatial `domicilios` layer +
  `individuos` attribute table); the **GeoJSON** files also load into QGIS,
  uMap, kepler.gl etc. — persons are exported as points at their dwelling's
  location.

Outputs: `pop.domicilios` (GeoDataFrame of dwellings), `pop.individuos`
(DataFrame of persons), `pop.validate()` (census-consistency report).

### What changed since the dissertation

* **Correctness**: no more silent population loss (household assignment is
  reconciled and reported); fixed no-op version check, hard-coded DLL path,
  blocking `input()`, infinite recursion in point sampling, removed
  `shapely.vectorized` import, int round-trips on sector codes; reproducible
  per-stage RNG instead of a global seed.
* **Performance**: vectorized person expansion and attribute assignment,
  vectorized point-in-polygon, one-pass CNEFE sector grouping, single
  transaction SpatiaLite inserts, mesh-aligned aggregate loading.
* **Algorithm**: marginals-preserving imputation for masked cells, declining
  within-band age profiles, family-matching for children, integrated
  statistical validation (exact sex×age marginals per tract, dwelling totals,
  TVD), optional WorldPop density-weighted dwelling placement.
* **Compatibility**: `SymPop`/`SDM` import shims keep legacy notebooks working.

### License

MIT — see [LICENSE](LICENSE).
