"""Loader for CNEFE address-register files (one CSV per municipality)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from synthpop_br.data.aggregates import normalize_sector_codes, read_csv

LOG = logging.getLogger(__name__)

# Columns required by the synthesis algorithm
REQUIRED_COLUMNS = (
    "COD_SETOR",
    "COD_UNICO_ENDERECO",
    "COD_ESPECIE",
    "COD_TIPO_ESPECI",
    "LONGITUDE",
    "LATITUDE",
    "DSC_LOCALIDADE",
)


@dataclass
class CnefeData:
    """CNEFE records relevant for population synthesis.

    Attributes:
        codes: sector code per record (legacy normalisation: IBGE CNEFE sector
            codes carry one trailing character relative to mesh ``CD_SETOR``).
        endereco: unique address id per record.
        especie: register species (1 = particular dwelling, 2 = collective).
        tipo_especie: dwelling subtype code (101 casa, 102 vila, 103 apartamento).
        localidade: locality description.
        x, y: longitude/latitude arrays (NaN-free; undecodable rows are dropped).
    """

    codes: np.ndarray          # str
    endereco: np.ndarray       # int64
    especie: np.ndarray        # int64
    tipo_especie: np.ndarray   # int64
    localidade: np.ndarray     # object
    x: np.ndarray              # float64
    y: np.ndarray              # float64

    def positions_by_sector(self) -> dict[str, np.ndarray]:
        """Return sector code -> record positions, computed once."""
        if not hasattr(self, "_sector_groups"):
            if len(self.codes) == 0:
                self._sector_groups = {}
                return self._sector_groups
            order = np.argsort(self.codes, kind="stable")
            sorted_codes = self.codes[order]
            boundaries = np.flatnonzero(sorted_codes[1:] != sorted_codes[:-1]) + 1
            starts = np.concatenate([[0], boundaries])
            keys = sorted_codes[starts]
            self._sector_groups = dict(
                zip(keys, np.split(order, boundaries), strict=True)
            )
        return self._sector_groups


def load_cnefe(path: str | Path) -> CnefeData:
    """Load a municipality CNEFE CSV."""
    df = read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(f"CNEFE file is missing required columns: {missing}")

    df = df.copy()
    df["COD_setor"] = normalize_sector_codes(df["COD_SETOR"]).str[:-1]
    for col in ("COD_UNICO_ENDERECO", "COD_ESPECIE", "COD_TIPO_ESPECI", "LONGITUDE", "LATITUDE"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    before = len(df)
    df = df.dropna(subset=["LONGITUDE", "LATITUDE", "COD_UNICO_ENDERECO"])
    if len(df) < before:
        LOG.warning("Dropped %d CNEFE rows with invalid coordinates/ids", before - len(df))

    return CnefeData(
        codes=df["COD_setor"].to_numpy(dtype=str),
        endereco=df["COD_UNICO_ENDERECO"].to_numpy(dtype=np.int64),
        especie=df["COD_ESPECIE"].to_numpy(dtype=np.int64),
        tipo_especie=df["COD_TIPO_ESPECI"].fillna(0).to_numpy(dtype=np.int64),
        localidade=df["DSC_LOCALIDADE"].to_numpy(dtype=object),
        x=df["LONGITUDE"].to_numpy(dtype=np.float64),
        y=df["LATITUDE"].to_numpy(dtype=np.float64),
    )
