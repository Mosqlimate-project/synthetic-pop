"""Shared fixtures: a tiny but internally consistent synthetic municipality.

Three census tracts (A, B, C) with hand-written aggregates that satisfy every
marginal constraint the algorithm relies on, plus a small CNEFE register with
real and out-of-polygon addresses.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from synthpop_br.codes import (
    ADULT_RACE_VARS,
    AGE_TOTAL_COLUMNS,
    KID_RACE_VARS,
    LITERACY_VARS,
    PERSON_TYPE_VARS,
    SEX_AGE_COLUMNS,
)

SECTOR_A = "3304557010001"
SECTOR_B = "3304557010002"
SECTOR_C = "3304557010003"
SECTORS = [SECTOR_A, SECTOR_B, SECTOR_C]
MUNICIPIO = "Testolândia"

# sex x age band counts per sector (missing bands are zero)
DEMOGRAPHIA_COUNTS = {
    SECTOR_A: {
        "M0a": 2, "M0b": 1, "M1a": 1, "M1b": 2, "M2a": 1, "M3": 1, "M4": 1, "M7": 1,
        "F0a": 1, "F0b": 1, "F1a": 1, "F1b": 1, "F2a": 1, "F3": 1, "F5": 1, "F7": 1,
    },
    SECTOR_B: {
        "M0a": 1, "M1b": 1, "M3": 1, "M6": 1,
        "F0b": 1, "F1b": 2, "F3": 1, "F6": 1,
    },
    SECTOR_C: {},
}

# adult race counts (labels like 'a1b_B'); keys: sector -> {label: count}
ADULT_RACE_COUNTS = {
    SECTOR_A: {
        "a1b_B": 2, "a1b_C": 1,
        "a2a_B": 1, "a2a_C": 1,
        "a3a_B": 1, "a3a_C": 1,
        "a4a_B": 1,
        "a5a_C": 1,
        "a7_B": 1, "a7_E": 1,
    },
    SECTOR_B: {
        "a1b_B": 1, "a1b_C": 2,
        "a3a_B": 1, "a3a_E": 1,
        "a6a_C": 2,
    },
}

# children race counts: M0/F0 (0-9) and a__ (0-14 pool used for 10-14)
KID_RACE_COUNTS = {
    SECTOR_A: {"M0_B": 2, "M0_C": 1, "F0_B": 1, "F0_C": 1, "a__B": 4, "a__C": 3},
    SECTOR_B: {"M0_B": 1, "F0_E": 1},
}

# literacy: {sector -> {(group, race): (n_S, n_N)}}
LITERACY_COUNTS = {
    SECTOR_A: {
        ("g1", "B"): (3, 0), ("g1", "C"): (1, 1),
        ("g2", "B"): (2, 0), ("g2", "C"): (1, 1),
        ("g3", "B"): (1, 0), ("g3", "E"): (1, 0),
    },
    SECTOR_B: {
        ("g1", "B"): (1, 0), ("g1", "C"): (1, 1),
        ("g2", "B"): (1, 0), ("g2", "E"): (1, 0),
        ("g3", "C"): (2, 0),
    },
}

# household aggregates: V-code -> count per sector
HOUSEHOLD_COUNTS = {
    SECTOR_A: {
        "V00001": 6, "V00047": 3, "V00048": 1, "V00049": 1,
        "V00017": 2, "V00018": 2, "V00019": 1, "V00026": 1,  # m1, m2, m3, m10
        "V00008": 5, "V00011": 10, "V00014": 8,
    },
    SECTOR_B: {
        "V00001": 4, "V00047": 2, "V00049": 1,
        "V00017": 1, "V00018": 2,  # m1, m2 (one 'sem_num_moradores' implied)
        "V00008": 2, "V00011": 4, "V00014": 5,
    },
    SECTOR_C: {
        "V00001": 0,
        "V00002": 1, "V00053": 1, "V00027": 1,  # 1 improvised dwelling, m1
        "V00003": 1, "V00059": 1, "V00046": 1,  # 1 collective dwelling, m10
    },
}

CNEFE_ROWS = [
    # COD_SETOR carries the extra trailing character the loader strips
    (SECTOR_A + "5", 1000001, 1, 101, 0.002, 0.002, "Centro"),
    (SECTOR_A + "5", 1000002, 1, 101, 0.008, 0.008, "Centro"),
    (SECTOR_A + "5", 1000003, 1, 103, 0.005, 0.005, "Centro"),
    (SECTOR_A + "5", 2000001, 2, 601, 0.004, 0.004, "Centro"),
    (SECTOR_B + "5", 1000004, 1, 101, 0.025, 0.005, "Lagoa"),
    (SECTOR_B + "5", 1000005, 1, 101, 0.500, 0.500, "Lagoa"),  # outside every polygon
]


def _demografia_frame() -> pd.DataFrame:
    rows = []
    for sector in SECTORS:
        counts = DEMOGRAPHIA_COUNTS.get(sector, {})
        row = {"CD_setor": sector}
        for band in SEX_AGE_COLUMNS:
            row[band] = counts.get(band, 0)
        row["M"] = sum(v for k, v in counts.items() if k.startswith("M"))
        row["F"] = sum(v for k, v in counts.items() if k.startswith("F"))
        row["T"] = row["M"] + row["F"]
        for band in AGE_TOTAL_COLUMNS:
            bare = band[1:]
            row[band] = counts.get(f"M{bare}", 0) + counts.get(f"F{bare}", 0)
        rows.append(row)
    return pd.DataFrame(rows)


def _alfabetizacao_frame() -> pd.DataFrame:
    rows = []
    for sector in SECTORS:
        row = {"CD_setor": sector}
        race_counts = {label: 0 for label in set(ADULT_RACE_VARS.values())}
        for label, n in ADULT_RACE_COUNTS.get(sector, {}).items():
            race_counts[label] = n
        for var, label in ADULT_RACE_VARS.items():
            row[var] = race_counts[label]
        rows.append(row)
    df = pd.DataFrame(rows)
    for var, label in LITERACY_VARS.items():
        g, rest = label.split("_", 1)
        race, lit = rest.split("_")
        df[var] = [
            LITERACY_COUNTS.get(sector, {}).get((g, race), (0, 0))[0 if lit == "S" else 1]
            for sector in SECTORS
        ]
    return df


def _cor_frame() -> pd.DataFrame:
    rows = []
    for sector in SECTORS:
        row = {"CD_SETOR": sector}
        counts = KID_RACE_COUNTS.get(sector, {})
        for var, label in KID_RACE_VARS.items():
            row[var] = counts.get(label, 0)
        rows.append(row)
    return pd.DataFrame(rows)


def _domicilio_frame() -> pd.DataFrame:
    rows = []
    all_vars = sorted(
        {var for sector in HOUSEHOLD_COUNTS.values() for var in sector}
        | set(PERSON_TYPE_VARS)
    )
    for sector in SECTORS:
        counts = HOUSEHOLD_COUNTS.get(sector, {})
        row = {"CD_setor": sector}
        for var in all_vars:
            row[var] = counts.get(var, 0)
        rows.append(row)
    return pd.DataFrame(rows)


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("data")
    _demografia_frame().to_csv(out / "demografia.csv", sep=";", index=False)
    _alfabetizacao_frame().to_csv(out / "alfabetizacao.csv", sep=";", index=False)
    _cor_frame().to_csv(out / "cor.csv", sep=";", index=False)
    _domicilio_frame().to_csv(out / "domicilio.csv", sep=";", index=False)

    boxes = [box(0, 0, 0.01, 0.01), box(0.02, 0, 0.03, 0.01), box(0.04, 0, 0.05, 0.01)]
    mesh = gpd.GeoDataFrame(
        {
            "CD_SETOR": SECTORS,
            "SITUACAO": ["URBANA", "URBANA", "RURAL"],
            "NM_UF": ["RJ"] * 3,
            "NM_MUN": [MUNICIPIO] * 3,
            "NM_DIST": ["Distrito 1"] * 3,
            "NM_SUBDIST": ["Subdist 1"] * 3,
            "NM_BAIRRO": ["Bairro A", "Bairro B", "Bairro C"],
            "NM_AGLOM": ["Aglo"] * 3,
            "NM_RGINT": ["RIO DE JANEIRO"] * 3,
        },
        geometry=boxes,
        crs="EPSG:4326",
    )
    mesh.to_file(out / "mesh.gpkg", layer="setores", driver="GPKG")

    pd.DataFrame(
        CNEFE_ROWS,
        columns=["COD_SETOR", "COD_UNICO_ENDERECO", "COD_ESPECIE", "COD_TIPO_ESPECI",
                 "LONGITUDE", "LATITUDE", "DSC_LOCALIDADE"],
    ).to_csv(out / "cnefe.csv", sep=";", index=False)

    return out


@pytest.fixture(scope="module")
def pop(population_factory):
    """A fully generated population for the fixture municipality."""
    return population_factory(seed=97)


@pytest.fixture(scope="session")
def population_factory(data_dir):
    """Build a SyntheticPopulation with the test municipality."""
    from synthpop_br import SynthConfig, SyntheticPopulation

    def factory(seed: int = 97, **config_kwargs):
        cfg = SynthConfig(seed=seed, **config_kwargs)
        return SyntheticPopulation(
            agg_demografia=data_dir / "demografia.csv",
            agg_alfabetizacao=data_dir / "alfabetizacao.csv",
            agg_cor=data_dir / "cor.csv",
            agg_domicilio=data_dir / "domicilio.csv",
            config=cfg,
        ).generate_population(MUNICIPIO, str(data_dir / "mesh.gpkg"), str(data_dir / "cnefe.csv"))

    return factory
