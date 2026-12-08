"""Unit tests for geometry helpers, age sampling and imputation."""

from __future__ import annotations

import numpy as np
import pandas as pd
from shapely.geometry import box

from synthpop_br.data.aggregates import load_demografia
from synthpop_br.geometry import points_in_polygon, points_within
from synthpop_br.individuals import _ragged_rows, sample_ages


def test_ragged_rows():
    rows = _ragged_rows(np.array([10, 20]), np.array([2, 3]))
    assert rows.tolist() == [10, 11, 20, 21, 22]


def test_ragged_rows_empty():
    assert len(_ragged_rows(np.array([0, 5]), np.array([0, 0]))) == 0


def test_points_in_polygon_count_and_containment():
    rng = np.random.default_rng(0)
    square = box(0, 0, 1, 1)
    pts = points_in_polygon(square, 500, rng)
    assert len(pts) == 500
    inside = points_within(pts[:, 0], pts[:, 1], square)
    assert len(inside) == 500


def test_points_in_polygon_small_polygon():
    rng = np.random.default_rng(1)
    sliver = box(0, 0, 0.001, 1e-5)  # tiny fraction of its bbox
    pts = points_in_polygon(sliver, 50, rng)
    assert len(pts) == 50
    assert all(0 <= x <= 0.001 and 0 <= y <= 1e-5 for x, y in pts)


def test_sample_ages_within_band_bounds():
    rng = np.random.default_rng(2)
    bands = np.array(["0a", "0b", "1b", "3", "7", "8"] * 100, dtype=object)
    for profile in ("uniform", "declining"):
        ages = sample_ages(bands, rng, profile)
        assert (ages[bands == "0a"] < 5).all()
        assert ((ages[bands == "0b"] >= 5) & (ages[bands == "0b"] < 10)).all()
        assert ((ages[bands == "1b"] >= 15) & (ages[bands == "1b"] < 20)).all()
        assert ((ages[bands == "3"] >= 30) & (ages[bands == "3"] < 40)).all()
        assert ((ages[bands == "7"] >= 70) & (ages[bands == "7"] < 80)).all()
        assert (ages[bands == "8"] >= 80).all()


def test_sample_ages_declining_prefers_younger():
    rng = np.random.default_rng(3)
    bands = np.full(20_000, "3", dtype=object)
    ages = sample_ages(bands, rng, "declining")
    first_half = (ages < 35).mean()
    assert first_half > 0.55  # weights decrease linearly within the band


def _write_raw_demografia(path, sector="3304557010001"):
    """Raw IBGE-style demografia table: M, M7 and a7 are masked."""
    from synthpop_br.codes import DEMOGRAPHIA_VARS

    inv = {name: var for var, name in DEMOGRAPHIA_VARS.items()}  # semantic -> V code
    known = {
        "T": 18, "M": "X", "F": 8,  # M masked; T - F must recover it
        "M0a": 2, "M0b": 1, "M1a": 1, "M1b": 2, "M2a": 1, "M2b": 0,
        "M3": 1, "M4": 1, "M5": 0, "M6": 0, "M7": "X",
        "F0a": 1, "F0b": 1, "F1a": 1, "F1b": 1, "F2a": 1, "F2b": 0,
        "F3": 1, "F4": 0, "F5": 1, "F6": 0, "F7": 1,
        "a0a": 3, "a0b": 2, "a1a": 2, "a1b": 3, "a2a": 2, "a2b": 0,
        "a3": 2, "a4": 1, "a5": 1, "a6": 0, "a7": "X",
    }
    row = {"CD_setor": sector}
    row.update({inv.get(name, name): value for name, value in known.items()})
    pd.DataFrame([row]).to_csv(path, sep=";", index=False)


def test_complete_demografia_recovers_masked_cells(tmp_path):
    raw_path = tmp_path / "demografia_raw.csv"
    _write_raw_demografia(raw_path)
    table = load_demografia(raw_path)
    counts = table.counts
    assert counts.at[0, "M"] == 10          # T - F
    assert counts.at[0, "M7"] == 1          # minimal count completing the band
    assert counts.at[0, "a7"] == 2          # M7 + F7
    assert counts.at[0, "T"] == 18
    # marginals preserved for the known cells
    assert counts.at[0, "M0a"] == 2 and counts.at[0, "F7"] == 1
