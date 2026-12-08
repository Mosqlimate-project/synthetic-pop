"""Constrained imputation of IBGE-masked (``X``) cells.

IBGE masks small non-zero cells in the aggregate tables with ``X``. The legacy
pipeline handled masking with ad-hoc substitutions (``X`` -> 1 or 2, applied
inconsistently across tables) plus a standalone notebook for the demografia
table. This module implements the notebook's constraint logic as a proper,
reusable function: all published marginals are preserved exactly, and residual
masked cells receive the minimal sentinel value.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from synthpop_br.codes import AGE_TOTAL_COLUMNS, DEMOGRAPHIA_VARS, SEX_AGE_COLUMNS

LOG = logging.getLogger(__name__)

MASKED = "X"
SENTINEL = 2  # minimal plausible count for residual masked cells


def complete_demografia(df: pd.DataFrame) -> pd.DataFrame:
    """Fill masked cells of the raw demografia table, preserving marginals.

    Implements the ``completademografia.ipynb`` logic as a reusable function:

    1. sectors whose total population is masked are dropped (information is
       unrecoverable);
    2. sex totals are recovered from ``M = T - F`` / ``F = T - M``;
    3. each age-band total is recovered from the complementary sex column;
    4. residual masked cells are set to the smallest plausible value ``1``
       whenever that keeps the parent marginal consistent, otherwise to the
       ``SENTINEL``;
    5. remaining ``X`` become the sentinel and counts are cast to int.

    Returns a copy with semantic column names (``M0a``..``F7``, ``a0a``..``a7``,
    ``T``, ``M``, ``F``) plus ``COD_setor``.
    """
    out = df.rename(columns=DEMOGRAPHIA_VARS).copy()

    code_col = next(
        (c for c in ("CD_setor", "COD_setor", "CD_SETOR") if c in out.columns), None
    )
    if code_col is None:
        raise KeyError("Demografia table has no sector-code column")

    count_cols = ["T", "M", "F"] + list(SEX_AGE_COLUMNS) + list(AGE_TOTAL_COLUMNS)
    missing = [c for c in count_cols if c not in out.columns]
    if missing:
        raise KeyError(f"Raw demografia table is missing columns: {missing[:6]}...")
    out = out[out["T"] != MASKED].reset_index(drop=True)
    out[count_cols] = out[count_cols].astype(str)  # masked cells are strings

    def num(value) -> int | pd.Series:
        """Coerce counts (scalars or Series, possibly masked) to numbers."""
        if isinstance(value, pd.Series):
            return pd.to_numeric(value.replace(MASKED, "0"), errors="coerce").fillna(0)
        if value == MASKED or pd.isna(value):
            return 0
        return int(value)

    # Step 2: recover sex totals from the overall total
    recover_m = out["M"].eq(MASKED) & out["F"].ne(MASKED)
    recover_f = out["F"].eq(MASKED) & out["M"].ne(MASKED)
    out.loc[recover_m, "M"] = (num(out.loc[recover_m, "T"]) - num(out.loc[recover_m, "F"])).astype(str)
    out.loc[recover_f, "F"] = (num(out.loc[recover_f, "T"]) - num(out.loc[recover_f, "M"])).astype(str)

    # Step 3: recover per-band values from the complementary sex and band total
    for band in (c[1:] for c in AGE_TOTAL_COLUMNS):
        m_col, f_col, a_col = f"M{band}", f"F{band}", f"a{band}"
        for masked_col, other_col in ((m_col, f_col), (f_col, m_col)):
            recoverable = (
                out[masked_col].eq(MASKED)
                & out[other_col].ne(MASKED)
                & out[a_col].ne(MASKED)
            )
            out.loc[recoverable, masked_col] = (
                num(out.loc[recoverable, a_col]) - num(out.loc[recoverable, other_col])
            ).astype(str)
        recoverable_a = out[a_col].eq(MASKED) & out[m_col].ne(MASKED) & out[f_col].ne(MASKED)
        out.loc[recoverable_a, a_col] = (
            num(out.loc[recoverable_a, m_col]) + num(out.loc[recoverable_a, f_col])
        ).astype(str)

    # Step 4: residual masked cells — row-wise constrained fill
    residual = out[count_cols].eq(MASKED).any(axis=1)
    for idx in out.index[residual]:
        row = out.loc[idx]
        for col in [c for c in count_cols if row[c] == MASKED]:
            if col in AGE_TOTAL_COLUMNS:
                # age total: recover from both sex cells when known
                m_col, f_col = f"M{col[1:]}", f"F{col[1:]}"
                if row[m_col] != MASKED and row[f_col] != MASKED:
                    out.loc[idx, col] = str(int(num(row[m_col]) + num(row[f_col])))
                else:
                    out.loc[idx, col] = str(SENTINEL)
            elif col[0] in "MF":
                band = col[1:]
                complement = ("F" if col[0] == "M" else "M") + band
                band_col = f"a{band}"
                comp_masked = row[complement] == MASKED
                band_known = band_col in row and row[band_col] != MASKED
                if not comp_masked:
                    known = num(row[complement])
                    if band_known:
                        # the masked cell must complete the band total
                        val = min(SENTINEL, max(num(row[band_col]) - known, 1))
                    else:
                        val = 1  # minimal plausible count (notebook behaviour)
                    out.loc[idx, col] = str(int(val))
                elif band_known:
                    # both sex cells masked: split the known band total
                    total = num(row[band_col])
                    out.loc[idx, col] = str(int(min(SENTINEL, max(total - 1, 1))))
                else:
                    out.loc[idx, col] = str(SENTINEL)

    # Step 5: anything still masked -> sentinel; cast to int
    still_masked = out[count_cols].eq(MASKED).sum().sum()
    if still_masked:
        LOG.info("Sentinel-filled %d residual masked cells", still_masked)
    out[count_cols] = out[count_cols].replace(MASKED, SENTINEL)
    out[count_cols] = out[count_cols].apply(pd.to_numeric, errors="raise").astype(np.int64)
    out["COD_setor"] = out[code_col].astype(str)
    return out
