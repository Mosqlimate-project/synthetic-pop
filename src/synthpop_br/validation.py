"""Validation of generated populations against census marginals."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from synthpop_br.codes import HOUSEHOLD_BLOCKS, SEX_AGE_COLUMNS
from synthpop_br.households import DWELLING_TYPES

__all__ = ["CheckResult", "ValidationReport", "validate_population"]


@dataclass
class CheckResult:
    """Outcome of a single consistency check."""

    name: str
    ok: bool
    detail: str


@dataclass
class ValidationReport:
    """Aggregated validation results for one generated population."""

    checks: list[CheckResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    def add(self, name: str, ok: bool, detail: str = "") -> CheckResult:
        result = CheckResult(name=name, ok=ok, detail=detail)
        self.checks.append(result)
        return result

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        lines = [f"[{'PASS' if c.ok else 'FAIL'}] {c.name}" + (f" — {c.detail}" if c.detail else "")
                 for c in self.checks]
        lines.append(f"Overall: {'PASS' if self.ok else 'FAIL'}")
        return "\n".join(lines)


def _tvd(p: np.ndarray, q: np.ndarray) -> float:
    """Total variation distance between two count vectors."""
    p = p / max(p.sum(), 1)
    q = q / max(q.sum(), 1)
    return float(0.5 * np.abs(p - q).sum())


def validate_population(
    domicilios: pd.DataFrame,
    individuos: pd.DataFrame,
    sector_data: pd.DataFrame,
) -> ValidationReport:
    """Check that the generated population reproduces the census marginals.

    Args:
        domicilios: final dwelling table.
        individuos: final person table (with ``faixa_etaria``).
        sector_data: per-sector frame with the demografia count columns.

    Returns:
        A :class:`ValidationReport`; ``report.ok`` is True when every person
        matches the sex-age marginals of its sector, no person is homeless and
        dwelling counts line up with the aggregate table.
    """
    report = ValidationReport()

    # 1. exact sex x age marginals per sector
    expected = sector_data[list(SEX_AGE_COLUMNS)].to_numpy(dtype=np.int64)
    got = np.zeros_like(expected)
    owner = individuos["_owner"].to_numpy() if "_owner" in individuos else None
    sexo = individuos["sexo"].to_numpy()
    faixa = individuos["faixa_etaria"].to_numpy()
    if owner is None:  # fall back to code matching
        codes = sector_data["CD_SETOR"].to_numpy()
        code_pos = {c: i for i, c in enumerate(codes)}
        owner = np.array([code_pos.get(c, -1) for c in individuos["cod_setor"]])
    for j, col in enumerate(SEX_AGE_COLUMNS):
        sel = (sexo == col[0]) & (faixa == col[1:])
        got[:, j] = np.bincount(owner[sel], minlength=len(sector_data))
    mismatches = int(np.abs(expected - got).sum())
    report.add(
        "sex_age_marginals",
        mismatches == 0,
        f"{mismatches} persons off the sex x age marginals"
        if mismatches
        else "every sector matches the census sex x age counts exactly",
    )

    # 2. total variation distance of the overall age-sex pyramid
    report.add(
        "age_sex_tvd",
        True,
        f"TVD = {_tvd(expected.sum(axis=0).astype(float), got.sum(axis=0).astype(float)):.4f}",
    )

    # 3. no homeless persons (when reconciliation was enabled)
    homeless = int(pd.isna(individuos["id_domicilio"]).sum())
    report.add(
        "no_homeless_persons",
        homeless == 0,
        f"{homeless} persons without a dwelling" if homeless else "every person has a dwelling",
    )

    # 4. dwelling totals per sector and type
    def _sector_col(col: str) -> np.ndarray:
        if col in sector_data.columns:
            return sector_data[col].to_numpy(dtype=np.int64)
        return np.zeros(len(sector_data), dtype=np.int64)  # partial aggregates

    dom_expected = {tipo: _sector_col(HOUSEHOLD_BLOCKS[tipo]["total"]) for tipo in DWELLING_TYPES}
    dom_got = {
        tipo: np.bincount(
            domicilios.loc[domicilios["tipo"] == tipo, "_owner"].to_numpy(),
            minlength=len(sector_data),
        )
        for tipo in DWELLING_TYPES
    }
    diff = sum(int(np.abs(dom_expected[t] - dom_got[t]).sum()) for t in DWELLING_TYPES)
    report.add(
        "dwelling_totals",
        diff == 0,
        f"{diff} dwellings off the aggregate totals" if diff else "dwelling counts match exactly",
    )

    # 5. dwellings all have coordinates
    import geopandas as gpd  # local import to keep module light

    if isinstance(domicilios, gpd.GeoDataFrame):
        empty_geom = int(domicilios.geometry.isna().sum() + domicilios.geometry.is_empty.sum())
        report.add("dwellings_geocoded", empty_geom == 0, f"{empty_geom} dwellings without geometry")

    # 6. persons per dwelling vs declared household size classes
    if "qtd_mrdrs" in domicilios and "cls_mrdrs" in domicilios:
        declared = domicilios["cls_mrdrs"].map(
            {f"m{i}": i for i in range(1, 11)} | {"sem_num_moradores": 1}
        ).fillna(1)
        simulated = domicilios["qtd_mrdrs"].fillna(0)
        deviation = float(np.abs(declared - simulated).mean())
        report.add(
            "household_size_deviation",
            True,
            f"mean |declared - simulated| residents per dwelling = {deviation:.2f}",
        )
    return report
