"""Person synthesis from census aggregates.

Generates the individual residents of every census tract, reproducing the
marginals of the demografia, alfabetizacao and cor_ou_raca tables exactly.

The legacy implementation scanned the full person table once per sector per
attribute (O(sectors x persons) boolean masks). This version expands count
tables with ``np.repeat``, maps entries to rows through pre-computed ragged
index arrays, and uses ``groupby.indices`` lookups for literacy assignment —
the source of the main speedup.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from synthpop_br.codes import (
    ADULT_BAND_GROUPS,
    BAND_AGE_SPEC,
    CHILD_BAND,
    ILLITERATE_BY_DEFAULT_BANDS,
    LITERACY_GROUP_MAP,
    MASKED_SENTINEL,
    RACE_LETTERS,
    SEX_AGE_COLUMNS,
    UNKNOWN_RACE,
    adult_band_labels,
    band_fe2,
)
from synthpop_br.config import SynthConfig

if TYPE_CHECKING:  # pragma: no cover
    from synthpop_br.data.aggregates import AggregateTable, AlfabetizacaoTables

LOG = logging.getLogger(__name__)


def _ragged_rows(starts: np.ndarray, lengths: np.ndarray) -> np.ndarray:
    """Concatenate ``arange(start, start + length)`` blocks into one array.

    ``starts`` and ``lengths`` are per-block arrays; returns the row indices of
    every block stacked in order.
    """
    lengths = np.asarray(lengths, dtype=np.int64)
    total = int(lengths.sum())
    if total == 0:
        return np.empty(0, dtype=np.int64)
    correction = np.concatenate([[0], np.cumsum(lengths)[:-1]])
    return np.repeat(starts - correction, lengths) + np.arange(total)


def _expand_raw(counts: np.ndarray, n_labels: int) -> tuple[np.ndarray, np.ndarray]:
    """Expand a per-sector count matrix into (owner, label_idx) entries.

    Entries come out sector-major (sector 0's labels first, then sector 1's,
    ...), each label repeated by its count.
    """
    n_sectors = counts.shape[0]
    owner = np.repeat(np.arange(n_sectors), counts.sum(axis=1))
    label_idx = np.repeat(np.tile(np.arange(n_labels), n_sectors), counts.ravel())
    return owner, label_idx


def _finalize_pool(
    owner: np.ndarray,
    label_idx: np.ndarray,
    n_labels: int,
    targets: np.ndarray,
    masked: np.ndarray,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """Pad/trim entries to the per-sector targets and shuffle within sectors.

    Deficits are padded with the unknown-race label; surpluses are trimmed by
    removing masked-race entries first (legacy semantics), then randomly.
    """
    totals = np.bincount(owner, minlength=len(targets))
    deficit = np.maximum(targets - totals, 0)
    surplus = np.maximum(totals - targets, 0)

    if deficit.any():
        pad_owner = np.repeat(np.arange(len(targets)), deficit)
        owner = np.concatenate([owner, pad_owner])
        label_idx = np.concatenate([label_idx, np.full(int(deficit.sum()), n_labels)])

    if surplus.any():
        # Masked flag per entry; unknown-race pads are never masked
        valid = label_idx < n_labels
        entry_masked = np.zeros(len(owner), dtype=bool)
        entry_masked[valid] = masked[owner[valid], label_idx[valid]]
        for o in np.flatnonzero(surplus):
            candidates = np.flatnonzero((owner == o) & entry_masked)
            n_drop = min(surplus[o], len(candidates))
            if n_drop > 0:
                drop = rng.choice(candidates, size=n_drop, replace=False)
                keep = np.ones(len(owner), dtype=bool)
                keep[drop] = False
                owner, label_idx, entry_masked = owner[keep], label_idx[keep], entry_masked[keep]
                surplus[o] -= n_drop
        if (surplus > 0).any():  # not enough masked entries: trim randomly
            for o in np.flatnonzero(surplus):
                candidates = np.flatnonzero(owner == o)
                excess = len(candidates) - targets[o]
                if excess <= 0:
                    continue
                drop = rng.choice(candidates, size=excess, replace=False)
                keep = np.ones(len(owner), dtype=bool)
                keep[drop] = False
                owner, label_idx = owner[keep], label_idx[keep]

    perm = np.lexsort((rng.random(len(owner)), owner))
    return owner[perm], label_idx[perm]


def sample_ages(
    bands: np.ndarray, rng: np.random.Generator, profile: str = "declining"
) -> np.ndarray:
    """Sample integer ages for fine age-band labels (vectorized).

    Profiles:
        ``uniform``: uniform within each band (legacy behaviour).
        ``declining``: linearly decreasing weight inside each band, which
        approximates real within-band age pyramids. The open-ended ``8`` band
        (80+) always uses the legacy exponential tail.
    """
    ages = np.empty(len(bands), dtype=np.int64)
    for band in pd.unique(bands):
        low, width = BAND_AGE_SPEC[band]
        sel = bands == band
        count = int(sel.sum())
        if width is None:  # 80+: right-skewed exponential tail (legacy)
            ages[sel] = low + rng.exponential(scale=3.5, size=count).astype(np.int64)
        elif profile == "uniform":
            ages[sel] = low + rng.integers(0, width, size=count)
        else:  # declining: weights p(a) ~ (width - a), sampled exactly
            weights = np.arange(width, 0, -1, dtype=np.float64)
            ages[sel] = low + rng.choice(width, size=count, p=weights / weights.sum())
    return ages


class _SectorBlocks:
    """Row-index bookkeeping for the sex x age-band blocks of the person table."""

    def __init__(self, band_counts: np.ndarray):
        self.starts: dict[str, int] = {}
        self.offsets: dict[str, np.ndarray] = {}
        start = 0
        for col in SEX_AGE_COLUMNS:
            counts = band_counts[:, SEX_AGE_COLUMNS.index(col)]
            self.starts[col] = start
            self.offsets[col] = np.concatenate([[0], np.cumsum(counts)])
            start += int(counts.sum())

    def total(self) -> int:
        last = SEX_AGE_COLUMNS[-1]
        return int(self.offsets[last][-1])

    def rows_for_blocks(self, cols: list[str], sector: slice | None = None) -> np.ndarray:
        """Row indices of the given band blocks, sector-major within each block."""
        parts = []
        for col in cols:
            counts = np.diff(self.offsets[col])
            if sector is not None:
                counts = counts[sector]
            parts.append(_ragged_rows(self.starts[col] + self.offsets[col][:-1], counts))
        return np.concatenate(parts) if parts else np.empty(0, dtype=np.int64)


def build_individuals(
    sector_data: pd.DataFrame,
    alf: AlfabetizacaoTables,
    cor: AggregateTable,
    rng: np.random.Generator,
    cfg: SynthConfig,
) -> pd.DataFrame:
    """Generate the person table for every sector in ``sector_data``.

    Args:
        sector_data: mesh attributes merged with demografia aggregate counts,
            one row per sector (``CD_SETOR`` holds the code).
        alf: alfabetizacao aggregate tables (adult race + literacy blocks).
        cor: cor_ou_raca aggregate table (children race).
        rng: random generator for this stage.
        cfg: synthesis configuration.

    Returns:
        DataFrame with columns ``cod_setor, _owner, sexo, faixa_etaria,
        idade, cor, alfabetizacao, tipo_domicilio, id_domicilio`` where
        ``_owner`` is the sector position in ``sector_data``.
    """
    n_sectors = len(sector_data)
    sector_codes = sector_data["CD_SETOR"].to_numpy(dtype=str)
    band_counts = sector_data[list(SEX_AGE_COLUMNS)].to_numpy(dtype=np.int64)
    blocks = _SectorBlocks(band_counts)

    # ------------------------------------------------------------------
    # 1. Base person table (band blocks, sector-major within each block).
    # ------------------------------------------------------------------
    cod_parts, owner_parts, sexo_parts, faixa_parts = [], [], [], []
    for col in SEX_AGE_COLUMNS:
        counts = np.diff(blocks.offsets[col])
        total = int(counts.sum())
        if total == 0:
            continue
        cod_parts.append(np.repeat(sector_codes, counts))
        owner_parts.append(np.repeat(np.arange(n_sectors), counts))
        sexo_parts.append(np.full(total, col[0], dtype=object))
        faixa_parts.append(np.full(total, col[1:], dtype=object))
    if not cod_parts:
        raise ValueError("No persons to generate: all demografia counts are zero")
    df = pd.DataFrame(
        {
            "cod_setor": np.concatenate(cod_parts),
            "_owner": np.concatenate(owner_parts),
            "sexo": np.concatenate(sexo_parts),
            "faixa_etaria": np.concatenate(faixa_parts),
        }
    )
    df["fe_2"] = pd.Series(None, index=df.index, dtype=object)
    df["cor"] = pd.Series(None, index=df.index, dtype=object)
    df["alfabetizacao"] = np.where(
        df["faixa_etaria"].isin(ILLITERATE_BY_DEFAULT_BANDS), "I", "S"
    )

    adult_counts, adult_masked = alf.adult_race.aligned_to(sector_data["CD_SETOR"])
    kid_counts, kid_masked = cor.aligned_to(sector_data["CD_SETOR"])
    lit_counts, _ = alf.literacy.aligned_to(sector_data["CD_SETOR"])

    def _entries_for_blocks(
        block_cols: list[str], owner: np.ndarray, targets: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        """Gather (owner, label_idx) entries in the row order of the blocks.

        Entries arrive sector-major; each block consumes its per-sector share
        sequentially (block 2 continues where block 1 stopped inside each
        sector's entry slice), so the gathered entries align one-to-one with
        ``_SectorBlocks.rows_for_blocks``.
        """
        entry_offsets = np.concatenate([[0], np.cumsum(targets)])
        parts_owner, parts_label = [], []
        consumed = np.zeros(len(targets), dtype=np.int64)
        for col in block_cols:
            counts_b = np.diff(blocks.offsets[col])
            starts = entry_offsets[:-1] + consumed
            positions = _ragged_rows(starts, counts_b)
            valid = positions < len(owner)
            parts_owner.append(owner[positions[valid]])
            parts_label.append(label_idx[positions[valid]])
            consumed += counts_b
        return np.concatenate(parts_owner), np.concatenate(parts_label)

    def _labels_to_values(
        labels: list[str], label_idx: np.ndarray, band: str | None
    ) -> tuple[np.ndarray, np.ndarray]:
        unknown = len(labels)
        cor_values = np.array(
            [UNKNOWN_RACE if i == unknown else labels[i][-1] for i in label_idx],
            dtype=object,
        )
        if band is None:
            fe_values = None
        else:
            fe_values = np.array(
                [band[1:] if i == unknown else band_fe2(labels[i], band) for i in label_idx],
                dtype=object,
            )
        return cor_values, fe_values

    def _apply(
        rows: np.ndarray, owner: np.ndarray, label_idx: np.ndarray,
        labels: list[str], band: str | None,
    ) -> None:
        size = min(len(rows), len(owner))
        if len(rows) != len(owner):
            LOG.warning(
                "Race table inconsistent with demografia (%d rows vs %d entries); "
                "reconciled by truncation", len(rows), len(owner),
            )
        rows = rows[:size]
        cor_values, fe_values = _labels_to_values(labels, label_idx[:size], band)
        df.loc[df.index[rows], "cor"] = cor_values
        if band is not None and fe_values is not None:
            df.iloc[rows, df.columns.get_loc("fe_2")] = fe_values

    # ------------------------------------------------------------------
    # 2. Adults (15+): fine band + race from the alfabetizacao table.
    # ------------------------------------------------------------------
    for band in ADULT_BAND_GROUPS:
        coarse = band[1:]
        labels = adult_band_labels(band)
        targets = sector_data[band].to_numpy(dtype=np.int64)
        counts = adult_counts[labels].to_numpy(dtype=np.int64)
        masked = adult_masked[labels].to_numpy(dtype=bool)
        owner, label_idx = _expand_raw(counts, len(labels))
        owner, label_idx = _finalize_pool(owner, label_idx, len(labels), targets, masked, rng)
        sex_cols = [c for c in SEX_AGE_COLUMNS if c[1:] == coarse]
        rows = blocks.rows_for_blocks(sex_cols)
        entry_owner, entry_label = _entries_for_blocks(sex_cols, owner, targets)
        _apply(rows, entry_owner, entry_label, labels, band)

    # ------------------------------------------------------------------
    # 3. Children: 0-9 boys/girls and 10-14, race from the cor table.
    # ------------------------------------------------------------------
    for sexo in ("M", "F"):
        prefix = f"{sexo}0"
        cols = [c for c in SEX_AGE_COLUMNS if c.startswith(prefix)]
        labels = [f"{prefix}_{race}" for race in RACE_LETTERS]
        targets = sector_data[cols].sum(axis=1).to_numpy(dtype=np.int64)
        counts = kid_counts[labels].to_numpy(dtype=np.int64)
        masked = kid_masked[labels].to_numpy(dtype=bool)
        owner, label_idx = _expand_raw(counts, len(labels))
        owner, label_idx = _finalize_pool(owner, label_idx, len(labels), targets, masked, rng)
        rows = blocks.rows_for_blocks(cols)
        entry_owner, entry_label = _entries_for_blocks(cols, owner, targets)
        _apply(rows, entry_owner, entry_label, labels, band=None)

    # 10-14: pool minus race entries already used by the 0-9 kids (legacy
    # 'memoria' logic), then padded/trimmed to the target counts.
    cols = [c for c in SEX_AGE_COLUMNS if c[1:] == CHILD_BAND]
    labels = [f"a__{race}" for race in RACE_LETTERS]
    targets = sector_data["a1a"].to_numpy(dtype=np.int64)
    counts = kid_counts[labels].to_numpy(dtype=np.int64)
    masked = kid_masked[labels].to_numpy(dtype=bool)
    owner, label_idx = _expand_raw(counts, len(labels))
    kid_rows = blocks.rows_for_blocks([c for c in SEX_AGE_COLUMNS if c[1:] in ("0a", "0b")])
    used = np.zeros((n_sectors, len(RACE_LETTERS)), dtype=np.int64)
    assigned_kid_cor = df["cor"].to_numpy()[kid_rows]
    assigned_kid_owner = df["_owner"].to_numpy()[kid_rows]
    for race_i, race in enumerate(RACE_LETTERS):
        used[:, race_i] = np.bincount(
            assigned_kid_owner[assigned_kid_cor == race], minlength=n_sectors
        )
    if used.any():
        entry_offsets = np.concatenate([[0], np.cumsum(targets)])
        keep = np.ones(len(owner), dtype=bool)
        for o in np.flatnonzero(used.any(axis=1)):
            lo, hi = entry_offsets[o], entry_offsets[o + 1]
            for race_i in range(len(RACE_LETTERS)):
                positions = np.flatnonzero(
                    (owner[lo:hi] == o) & (label_idx[lo:hi] == race_i)
                ) + lo
                n_remove = min(used[o, race_i], len(positions))
                if n_remove:
                    drop = rng.choice(positions, size=n_remove, replace=False)
                    keep[drop] = False
        owner, label_idx = owner[keep], label_idx[keep]
    owner, label_idx = _finalize_pool(owner, label_idx, len(labels), targets, masked, rng)
    rows = blocks.rows_for_blocks(cols)
    entry_owner, entry_label = _entries_for_blocks(cols, owner, targets)
    _apply(rows, entry_owner, entry_label, labels, band=None)

    # ------------------------------------------------------------------
    # 4. Literacy: mark illiterate persons by (sector, coarse group, race).
    # ------------------------------------------------------------------
    group_of_faixa = {fx: g for g, bands in LITERACY_GROUP_MAP.items() for fx in bands}
    df["_lit_group"] = df["faixa_etaria"].map(group_of_faixa)
    pool_indices = df.groupby(["_owner", "_lit_group", "cor"], dropna=False, sort=False).indices
    for o in range(n_sectors):
        for race in RACE_LETTERS:
            for g in LITERACY_GROUP_MAP:
                idx = pool_indices.get((o, g, race))
                if idx is None or len(idx) == 0:
                    continue
                n_illit = int(lit_counts.iloc[o][f"{g}_{race}_N"])
                n_lit = int(lit_counts.iloc[o][f"{g}_{race}_S"])
                if n_illit == MASKED_SENTINEL:  # masked cell: legacy heuristic
                    n_illit = max(len(idx) - n_lit, 1)
                n_illit = min(n_illit, len(idx))
                if n_illit <= 0:
                    continue
                chosen = rng.choice(idx, size=n_illit, replace=False)
                df.loc[df.index[chosen], "alfabetizacao"] = "N"

    # ------------------------------------------------------------------
    # 5. Ages from the fine bands (falling back to the coarse band).
    # ------------------------------------------------------------------
    fe = df["fe_2"].to_numpy(dtype=object)
    faixa = df["faixa_etaria"].to_numpy(dtype=object)
    bands = np.array(
        [f if isinstance(f, str) and f else fx for f, fx in zip(fe, faixa, strict=True)],
        dtype=object,
    )
    df["idade"] = sample_ages(bands, rng, cfg.age_profile)

    out = df[
        ["cod_setor", "_owner", "sexo", "faixa_etaria", "idade", "cor", "alfabetizacao"]
    ].copy()
    out["cor"] = out["cor"].fillna(UNKNOWN_RACE)
    out["tipo_domicilio"] = pd.Series(None, index=out.index, dtype=object)
    out["id_domicilio"] = np.nan
    return out
