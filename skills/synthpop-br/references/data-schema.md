# Data schemas: inputs, outputs, coded values

## Input tables (CSV, separator `;`, sector codes normalized to strings)

### Demografia (raw IBGE V-codes; auto-completed if masked cells present)

| V-code | Meaning |
|---|---|
| V01006 / V01007 / V01008 | total / male / female population |
| V01009..V01019 | males by band: M0a 0-4, M0b 5-9, M1a 10-14, M1b 15-19, M2a 20-24, M2b 25-29, M3 30-39, M4 40-49, M5 50-59, M6 60-69, M7 70-79 |
| V01020..V01030 | females by the same bands (F0a..F7) |
| V01031..V01041 | band totals both sexes: a0a..a7 |

Completed files may instead carry the semantic names directly (`T`, `M`, `F`, `M0a`..`F7`,
`a0a`..`a7`) plus `CD_setor`/`COD_setor`.

### Alfabetização

- Code column `CD_setor`.
- Adult race counts V00657..V00721 -> labels `<band>_<race>`: bands in order
  `a1b, a2a, a2b, a3a, a3b, a4a, a4b, a5a, a5b, a6a, a6b, a7, a8` x races `A..E`.
  Band groups consumed by the algorithm: `a1b`, `a2a`, `a2b`, `a3`..`a6` (each split into
  a/b halves), `a7` (+`a8` for 80+).
- Literacy counts V00870..V00899 -> `g{1,2,3}_{race}_{S,N}` where groups cover
  g1: 15-29 (faixa `1b`,`2a`,`2b`), g2: 30-59 (`3`,`4`,`5`), g3: 60-79 (`6`,`7`);
  `S` literate, `N` illiterate.

### Cor ou Raça (children)

- Code column `CD_SETOR`.
- V01392..V01396 `M0_A..M0_E` (boys 0-9), V01402..V01406 `F0_A..F0_E` (girls 0-9),
  V01372..V01376 `a__A..a__E` (race pool used for the 10-14 band).

### Domicílio (caracteristicas_domicilio1)

Code column `CD_setor`; blocks (all kept as V-code columns):

- permanent: residents V00017..V00026 (`m1`..`m10`), species V00047 casa / V00048 vila /
  V00049 ap, total V00001.
- improvised: residents V00027..V00036, species V00053 tenda / V00054 estabelecimento /
  V00055 natural / V00056 publico / V00057 n_residencial / V00058 veiculo, total V00002.
- collective: residents V00037..V00046, species V00059 asilo, V00060 hotel, V00061 alojamento,
  V00062 penitenciaria, V00063 outros_domicilios, V00064 albergue, V00065 abrigo,
  V00066 clinica_psi, V00067 orfanato, V00068 internacao_menores, V00069 quartel,
  total V00003.
- resident composition: V00008 per_crianca, V00009 imp_crianca, V00010 col_crianca,
  V00011 per_homem, V00012 imp_homem, V00013 col_homem, V00014 per_mulher, V00015 imp_mulher,
  V00016 col_mulher. Children = persons aged 0-9 (`0a`/`0b` bands); men/women targets include
  children already typed.

'Unnamed remainder' dwellings (`total - named species`) become especie `outros`; uncounted
household sizes become class `sem_num_moradores` (reported as `indef` in outputs).

### CNEFE (per municipality)

Required columns: `COD_SETOR` (carries one extra trailing character relative to mesh
`CD_SETOR` — stripped by the loader), `COD_UNICO_ENDERECO`, `COD_ESPECIE` (1 particular,
2 collective), `COD_TIPO_ESPECI` (101 casa, 102 vila, 103 apartamento), `LONGITUDE`,
`LATITUDE`, `DSC_LOCALIDADE`. Rows with undecodable coordinates are dropped with a warning.

### Mesh (shapefile/GeoPackage)

Required attributes: `CD_SETOR`, `SITUACAO`, `NM_UF`, `NM_MUN`, `NM_DIST`, `NM_SUBDIST`,
`NM_BAIRRO`, `NM_AGLOM`, `NM_RGINT`, `geometry` (polygons; EPSG:4326 expected for CNEFE
coordinate joins).

## Output tables

### `pop.domicilios` (GeoDataFrame, geometry `localizacao`, EPSG:4326)

| Column | Type | Values |
|---|---|---|
| domicilio | int | dwelling id (positional) |
| cod_setor | str | census tract code |
| uf, regiao, municipio, distrito, subdist, bairro, aglomerado | str | from mesh (NM_RGINT->regiao, NM_AGLOM->aglomerado) |
| localidade | str/None | CNEFE `DSC_LOCALIDADE` (CNEFE-sourced only) |
| situacao | str | mesh SITUACAO |
| fonte | str | `CNEFE` or `simulados` |
| endereco | str/None | CNEFE address id (None when simulated) |
| tipo | str | `permanente` / `improvisado` / `coletivo` |
| especie | str | casa, vila, ap, outros / tenda, estabelecimento, natural, publico, n_residencial, veiculo / asilo, hotel, alojamento, penitenciaria, outros_domicilios, albergue, abrigo, clinica_psi, orfanato, internacao_menores, quartel |
| cls_mrdrs | str | declared size class `m1`..`m10`, `sem_num_moradores`, or `indef` |
| qtd_mrdrs | int | simulated occupant count |

GeoPackage keeps an extra `_owner` column (sector row index used for validation); the
SpatiaLite writer selects exactly the schema columns above.

### `pop.individuos` (DataFrame)

| Column | Type | Values |
|---|---|---|
| individuo | int | person id (positional) |
| cod_setor | str | census tract code |
| sexo | str | `M` / `F` |
| idade | int | sampled age (band-consistent; 80+ from an exponential tail) |
| cor | str | race letter `A` Amarela, `B` Branca, `C` Parda, `D` Indígena, `E` Preta, `I` unknown (masked pad) |
| alfabetizacao | str | `S` literate, `N` illiterate, `I` too young (0-14) |
| tipo_domicilio | str | dwelling type assigned |
| id_domicilio | float/int | FK to `domicilios.domicilio` |
| faixa_etaria | str | census band (`0a`,`0b`,`1a`,`1b`,`2a`,`2b`,`3`..`7`) — kept in gpkg/parquet, dropped by the SpatiaLite writer |

`_owner` (sector row index) is retained in memory for validation. The GeoJSON person export
(`individuos.geojson`) additionally carries the point geometry of each person's dwelling.

### `pop.simulados_df`

`cod_setor, tipo, especie, id, x, y` — coordinates of simulated dwellings; `id` is unique
within `(cod_setor, tipo, especie)`.

## Coded values quick reference

- Race letters: A Amarela, B Branca, C Parda, D Indígena, E Preta; `I` unknown.
- Dwelling types: permanente, improvisado, coletivo. CNEFE `COD_ESPECIE`: 1 particular,
  2 collective.
- Size classes: `m1`..`m10` (residents), `sem_num_moradores` (undeclared).
- Fine bands map to ages: `Xa` = first half of decade, `Xb` = second half; single digits
  cover full decades; `7` = 70-79; `8` = 80+.
