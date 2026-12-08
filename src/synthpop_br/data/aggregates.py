"""Loaders for the four IBGE Census 2022 aggregate tables.

All loaders normalise sector codes to zero-padded strings (the legacy code
mixed ``int`` round-trips and float artifacts such as ``'3200501000001.0'``,
which silently broke joins) and expose masked cells (IBGE's ``X``) both as a
sentinel count of ``2`` — the legacy behaviour — and as an explicit boolean
matrix so the algorithm can treat them properly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from synthpop_br.codes import (
    ADULT_RACE_VARS,
    DEMOGRAPHIA_VARS,
    HOUSEHOLD_BLOCKS,
    KID_RACE_VARS,
    LITERACY_VARS,
    MASKED_SENTINEL,
)
from synthpop_br.imputation import complete_demografia

LOG = logging.getLogger(__name__)

SEPARATOR = ";"


def read_csv(path: str | Path, **kwargs) -> pd.DataFrame:
    """Read an IBGE aggregate CSV (semicolon-separated)."""
    return pd.read_csv(path, sep=SEPARATOR, **kwargs)


def normalize_sector_codes(series: pd.Series) -> pd.Series:
    """Normalise sector codes to clean strings.

    Handles floats read from CSVs (``3200501000001.0``), stray whitespace and
    non-string dtypes, without ever losing leading digits to int conversion.
    """
    out = series.astype(str).str.strip()
    return out.str.replace(r"\.0$", "", regex=True)


def _locate_code_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str:
    for col in candidates:
        if col in df.columns:
            return col
    raise KeyError(
        f"No sector-code column found; looked for {candidates}, "
        f"available columns: {list(df.columns)[:10]}..."
    )


@dataclass
class AggregateTable:
    """One block of aggregate counts keyed by sector code.

    Attributes:
        codes: sector codes (str), one row per sector.
        counts: integer count columns; masked cells hold ``MASKED_SENTINEL``.
        masked: boolean frame with the same shape, True where the source cell
            was masked (``X``).
    """

    codes: pd.Series
    counts: pd.DataFrame
    masked: pd.DataFrame

    def aligned_to(self, codes: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Return (counts, masked) matrices aligned to an external code order.

        Sectors missing from this table get zero counts and no masked cells.
        """
        counts = self.counts.copy()
        counts.index = pd.Index(self.codes.to_numpy(), name="code")
        masked = self.masked.copy()
        masked.index = pd.Index(self.codes.to_numpy(), name="code")
        idx = pd.Index(codes, name="code")
        counts = counts.reindex(idx).fillna(0).astype(np.int64)
        masked = masked.reindex(idx).fillna(False).astype(bool)
        return counts, masked


def _build_aggregate_table(
    df: pd.DataFrame, code_col: str, variables: dict[str, str]
) -> AggregateTable:
    missing = [v for v in variables if v not in df.columns]
    if missing:
        raise KeyError(f"Aggregate table is missing variable columns: {missing[:5]}...")
    raw = df[variables.keys()].astype(str)
    masked = raw.eq("X")
    counts = raw.replace("X", str(MASKED_SENTINEL)).apply(pd.to_numeric, errors="raise")
    counts = counts.astype(np.int64)
    counts.columns = [variables[c] for c in counts.columns]
    masked.columns = [variables[c] for c in masked.columns]
    codes = normalize_sector_codes(df[code_col]).rename("code")
    return AggregateTable(codes=codes, counts=counts, masked=masked)


def load_demografia(path: str | Path) -> AggregateTable:
    """Load the demografia aggregate table.

    Accepts both the raw IBGE file (``V010xx`` codes, masked cells present)
    and the pre-processed file produced by :func:`~synthpop_br.imputation.complete_demografia`;
    raw files are completed automatically.
    """
    df = read_csv(path)
    if "V01006" in df.columns:  # raw file -> complete masked cells first
        df = complete_demografia(df)
    code_col = _locate_code_column(df, ("CD_setor", "COD_setor", "CD_SETOR"))

    # Completed files may carry the semantic names directly
    sem_names = list(DEMOGRAPHIA_VARS.values())
    if all(name in df.columns for name in sem_names):
        variables = {name: name for name in sem_names}
    else:
        variables = DEMOGRAPHIA_VARS
    table = _build_aggregate_table(df, code_col, variables)
    return table


@dataclass
class AlfabetizacaoTables:
    """The alfabetizacao file contains two independent count blocks."""

    adult_race: AggregateTable   # race x fine age band, population 15+
    literacy: AggregateTable     # literate/illiterate x coarse age group x race


def load_alfabetizacao(path: str | Path) -> AlfabetizacaoTables:
    """Load the alfabetizacao aggregate table (adult race + literacy blocks)."""
    df = read_csv(path)
    code_col = _locate_code_column(df, ("CD_setor", "COD_setor", "CD_SETOR"))
    return AlfabetizacaoTables(
        adult_race=_build_aggregate_table(df, code_col, ADULT_RACE_VARS),
        literacy=_build_aggregate_table(df, code_col, LITERACY_VARS),
    )


def load_cor(path: str | Path) -> AggregateTable:
    """Load the cor_ou_raca aggregate table (race for children)."""
    df = read_csv(path)
    code_col = _locate_code_column(df, ("CD_SETOR", "CD_setor", "COD_setor"))
    return _build_aggregate_table(df, code_col, KID_RACE_VARS)


def load_domicilio(path: str | Path) -> pd.DataFrame:
    """Load the characteristics_domicilio1 aggregate table.

    Legacy cleaning semantics are preserved: rows whose count cells are all
    masked are dropped, remaining ``X`` cells become ``1`` (the census only
    masks a cell when the true value is small and non-zero), and all counts
    are cast to int. Sector codes stay strings.
    """
    df = read_csv(path)
    code_col = _locate_code_column(df, ("CD_setor", "COD_setor", "CD_SETOR"))
    codes = normalize_sector_codes(df[code_col]).rename("COD_setor")
    counts = df.drop(columns=[code_col])
    counts = counts.loc[~counts.eq("X").all(axis=1)]
    codes = codes.loc[counts.index]
    counts = counts.replace("X", 1).apply(pd.to_numeric, errors="raise").astype(np.int64)
    out = pd.DataFrame({"COD_setor": codes}).reset_index(drop=True)
    return pd.concat([out, counts.reset_index(drop=True)], axis=1)


def household_vars(tipo: str) -> dict[str, list[str]]:
    """Return the (residents, species, total) variable-name lists for a type."""
    block = HOUSEHOLD_BLOCKS[tipo]
    return {
        "residents": list(block["residents"].values()),
        "species": list(block["species"].values()),
        "total": [block["total"]],
    }


@dataclass
class Aggregates:
    """Bundle of the four aggregate tables, ready for synthesis."""

    demografia: AggregateTable
    alfabetizacao: AlfabetizacaoTables
    cor: AggregateTable
    domicilio: pd.DataFrame


def load_aggregates(
    demografia: str | Path,
    alfabetizacao: str | Path,
    cor: str | Path,
    domicilio: str | Path,
) -> Aggregates:
    """Load all four aggregate tables."""
    return Aggregates(
        demografia=load_demografia(demografia),
        alfabetizacao=load_alfabetizacao(alfabetizacao),
        cor=load_cor(cor),
        domicilio=load_domicilio(domicilio),
    )
