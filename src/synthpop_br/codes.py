"""IBGE Census 2022 variable-code registry.

Central mapping between the aggregate-table variable codes (``V``-numbers) and
the compact ``<band>_<race>`` style labels used by the synthesis algorithm.
Loaders, the algorithm and the test fixtures all share this single source of
truth.
"""

from __future__ import annotations

# Race/color categories (IBGE: A=Amarela, B=Branca, C=Parda, D=Indígena, E=Preta)
RACE_LETTERS = ("A", "B", "C", "D", "E")

# Sex x age-band columns of the (completed) demografia aggregate table.
# Band suffixes: '0a' 0-4, '0b' 5-9, '1a' 10-14, '1b' 15-19, '2a' 20-24,
# '2b' 25-29, '3' 30-39, '4' 40-49, '5' 50-59, '6' 60-69, '7' 70-79, '8' 80+.
SEX_AGE_COLUMNS = (
    "M0a", "M0b", "M1a", "M1b", "M2a", "M2b", "M3", "M4", "M5", "M6", "M7",
    "F0a", "F0b", "F1a", "F1b", "F2a", "F2b", "F3", "F4", "F5", "F6", "F7",
)

# Age-total columns (both sexes combined) of the demografia table.
AGE_TOTAL_COLUMNS = ("a0a", "a0b", "a1a", "a1b", "a2a", "a2b", "a3", "a4", "a5", "a6", "a7")

# Adult age bands whose race distribution comes from the alfabetizacao table.
ADULT_BAND_GROUPS = ("a1b", "a2a", "a2b", "a3", "a4", "a5", "a6", "a7")

CHILD_BAND = "1a"  # 10-14 year olds (race from the 'a__' columns)

# Bands for which literacy is unknown (too young to read/write census-wise)
ILLITERATE_BY_DEFAULT_BANDS = ("0a", "0b", "1a")


def _seq_vars(start: int, labels: list[str]) -> dict[str, str]:
    """Map sequential variable codes ``V<start>, V<start+1>, ...`` to labels."""
    return {f"V{start + i:05d}": label for i, label in enumerate(labels)}


def adult_band_labels(band: str) -> list[str]:
    """Return the ``<band>_<race>`` labels covering an adult band group.

    Mirrors the original algorithm:

    * ``a1b``, ``a2a``, ``a2b`` map to a single 5-year band;
    * ``a3``..``a6`` map to the pair ``<band>a``/``<band>b`` (two 5-year bands);
    * ``a7`` maps to the pair ``a7``/``a8`` (70-79 and 80+).
    """
    if band[-1] in "ab":
        bases = [band]
    elif band == "a7":
        bases = ["a7", "a8"]
    else:
        bases = [f"{band}a", f"{band}b"]
    return [f"{base}_{race}" for base in bases for race in RACE_LETTERS]


def band_fe2(label: str, band: str) -> str:
    """Fine age-band code encoded in a race label (``a3a_A`` -> ``3a``)."""
    if label == "I":  # padded unknown-race entry
        return band[1:]
    return label[1:-2]


# Race-count variables of the alfabetizacao table (population 15+), grouped by
# fine age band and race: V00657..V00721.
ADULT_RACE_VARS: dict[str, str] = _seq_vars(
    657,
    [label for band in ADULT_BAND_GROUPS for label in adult_band_labels(band)],
)

# Race-count variables of the cor_or_raca table for children:
# boys 0-9 (M0), girls 0-9 (F0) and 10-14 (a__).
KID_RACE_VARS: dict[str, str] = {
    **_seq_vars(1392, [f"M0_{race}" for race in RACE_LETTERS]),
    **_seq_vars(1402, [f"F0_{race}" for race in RACE_LETTERS]),
    **_seq_vars(1372, [f"a__{race}" for race in RACE_LETTERS]),
}

# Literacy variables of the alfabetizacao table: literate/illiterate counts by
# coarse age group and race, V00870..V00899.
LITERACY_VARS: dict[str, str] = _seq_vars(
    870,
    [f"g{g}_{race}_{lit}" for g in (1, 2, 3) for race in RACE_LETTERS for lit in ("S", "N")],
)

# Coarse age groups (by faixa_etaria value) covered by each literacy group.
LITERACY_GROUP_MAP: dict[str, tuple[str, ...]] = {
    "g1": ("1b", "2a", "2b"),  # 15-29
    "g2": ("3", "4", "5"),     # 30-59
    "g3": ("6", "7"),          # 60-79
}

# Raw demografia variable codes, renamed by the imputation module.
DEMOGRAPHIA_VARS: dict[str, str] = {
    "V01006": "T",
    "V01007": "M",
    "V01008": "F",
    **_seq_vars(1009, list(SEX_AGE_COLUMNS[:11])),   # V01009..V01019 -> M0a..M7
    **_seq_vars(1020, list(SEX_AGE_COLUMNS[11:])),   # V01020..V01030 -> F0a..F7
    **_seq_vars(1031, list(AGE_TOTAL_COLUMNS)),      # V01031..V01041 -> a0a..a7
}

# Dwelling-count blocks of the characteristics_domicilio1 aggregate table.
HOUSEHOLD_BLOCKS: dict[str, dict] = {
    "permanente": {
        "residents": _seq_vars(17, [f"m{i}" for i in range(1, 11)]),        # V00017..V00026
        "species": {"V00047": "casa", "V00048": "vila", "V00049": "ap"},    # V00047..V00049
        "total": "V00001",
    },
    "improvisado": {
        "residents": _seq_vars(27, [f"m{i}" for i in range(1, 11)]),        # V00027..V00036
        "species": {
            "V00053": "tenda",
            "V00054": "estabelecimento",
            "V00055": "natural",
            "V00056": "publico",
            "V00057": "n_residencial",
            "V00058": "veiculo",
        },
        "total": "V00002",
    },
    "coletivo": {
        "residents": _seq_vars(37, [f"m{i}" for i in range(1, 11)]),        # V00037..V00046
        "species": {
            "V00059": "asilo",
            "V00060": "hotel",
            "V00061": "alojamento",
            "V00062": "penitenciaria",
            "V00063": "outros_domicilios",
            "V00064": "albergue",
            "V00065": "abrigo",
            "V00066": "clinica_psi",
            "V00067": "orfanato",
            "V00068": "internacao_menores",
            "V00069": "quartel",
        },
        "total": "V00003",
    },
}

# Resident-count variables by dwelling type: children / men / women counts.
PERSON_TYPE_VARS: dict[str, str] = {
    "V00008": "per_crianca",
    "V00009": "imp_crianca",
    "V00010": "col_crianca",
    "V00011": "per_homem",
    "V00012": "imp_homem",
    "V00013": "col_homem",
    "V00014": "per_mulher",
    "V00015": "imp_mulher",
    "V00016": "col_mulher",
}

# Per-dwelling-type resident-count variables used by the assignment step.
PERSON_TYPE_VARS_BY_TIPO: dict[str, dict[str, str]] = {
    "permanente": {"crianca": "V00008", "homem": "V00011", "mulher": "V00014"},
    "improvisado": {"crianca": "V00009", "homem": "V00012", "mulher": "V00015"},
    "coletivo": {"crianca": "V00010", "homem": "V00013", "mulher": "V00016"},
}

# CNEFE registers: COD_ESPECIE 1 = particular dwelling, 2 = collective.
CNEFE_ESPECIE = {"permanente": 1, "coletivo": 2}
# Particular-dwelling subtypes in CNEFE.
CNEFE_PERMANENT_SPECIES = {101: "casa", 102: "vila", 103: "ap"}

UNKNOWN_RACE = "I"

# IBGE masks small non-zero cells with 'X'; the legacy pipeline substituted a
# sentinel value of 2 (and the literacy step keys off exactly that value).
MASKED_SENTINEL = 2

# Fine age-band -> (lowest age, band width). Width None means open-ended (80+).
BAND_AGE_SPEC: dict[str, tuple[int, int | None]] = {
    "0a": (0, 5), "0b": (5, 5),
    "1a": (10, 5), "1b": (15, 5),
    "2a": (20, 5), "2b": (25, 5),
    "3a": (30, 5), "3b": (35, 5),
    "4a": (40, 5), "4b": (45, 5),
    "5a": (50, 5), "5b": (55, 5),
    "6a": (60, 5), "6b": (65, 5),
    "3": (30, 10), "4": (40, 10), "5": (50, 10),
    "6": (60, 10), "7": (70, 10), "8": (80, None),
}

# Expected age bracket of the first resident used by family matching.
PARENTING_AGE_RANGE = (25, 59)
