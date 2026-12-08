"""Tests for output writers (GeoPackage, Parquet, SpatiaLite)."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pytest

from tests.conftest import SECTOR_A


def test_save_gpkg_roundtrip(pop, tmp_path):
    path = pop.save_population(tmp_path / "pop.gpkg", new_database=True)
    layers = {name for name, _ in __import__("pyogrio").list_layers(path)}
    assert {"domicilios", "individuos"} <= layers
    dom = gpd.read_file(path, layer="domicilios")
    ind = __import__("pyogrio").read_dataframe(path, layer="individuos")
    assert len(dom) == len(pop.domicilios)
    assert len(ind) == len(pop.individuos)
    assert (dom["cod_setor"] == SECTOR_A).sum() > 0
    assert dom.crs.to_epsg() == 4326


def test_save_parquet_roundtrip(pop, tmp_path):
    dom_path, ind_path = pop.save_population(tmp_path / "pop.parquet", new_database=True)
    dom = gpd.read_parquet(dom_path)
    ind = pd.read_parquet(ind_path)
    assert len(dom) == len(pop.domicilios)
    assert len(ind) == len(pop.individuos)
    assert dom.crs.to_epsg() == 4326


def test_save_spatialite(pop, tmp_path):
    pytest.importorskip("shapely")
    from synthpop_br.io.spatialite import SpatialDatabaseManager

    db_path = tmp_path / "pop.db"
    # probe: skip if the SpatiaLite extension is not available on this system
    probe = SpatialDatabaseManager(str(db_path) + ".probe")
    try:
        probe._connect()
    except RuntimeError:
        pytest.skip("SpatiaLite extension not available on this system")
    finally:
        probe.close()

    path = pop.save_population(db_path, new_database=True, format="spatialite")
    db = SpatialDatabaseManager(path)
    try:
        conn = db._connect()
        n_dom = conn.execute("SELECT COUNT(*) FROM domicilios").fetchone()[0]
        n_ind = conn.execute("SELECT COUNT(*) FROM individuos").fetchone()[0]
        assert n_dom == len(pop.domicilios)
        assert n_ind == len(pop.individuos)
        assert conn.execute(
            "SELECT COUNT(*) FROM domicilios WHERE localizacao IS NOT NULL"
        ).fetchone()[0] == n_dom
    finally:
        db.close()


def test_legacy_spatialite_validation_error(pop, tmp_path):
    from synthpop_br.io.spatialite import SpatialDatabaseManager

    probe = SpatialDatabaseManager(str(tmp_path / "probe.db"))
    try:
        probe._connect()
    except RuntimeError:
        pytest.skip("SpatiaLite extension not available on this system")
    finally:
        probe.close()

    bad = tmp_path / "bad.db"
    db = SpatialDatabaseManager(bad)
    try:
        db.create_database()
        # no tables created
        with pytest.raises(ValueError):
            pop.save_population(bad, new_database=False, format="spatialite")
    finally:
        db.close()
