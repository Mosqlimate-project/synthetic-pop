"""Tests for visualization exports (GeoJSON and interactive HTML)."""

from __future__ import annotations

import geopandas as gpd

from synthpop_br.io.viz import persons_as_points, save_geojson, save_html


def test_persons_as_points(pop):
    pts = persons_as_points(pop.domicilios, pop.individuos)
    assert len(pts) == len(pop.individuos)  # fixture: every dwelling geocoded
    assert pts.crs.to_epsg() == 4326
    # each person sits exactly on their dwelling
    ind = pop.individuos.set_index("individuo")
    dom = pop.domicilios.set_index("domicilio")
    for r in pts.head(20).itertuples(index=False):
        dw = dom.loc[int(ind.loc[r.individuo, "id_domicilio"])]
        dw_pt = dw["localizacao"]
        assert abs(r.geometry.x - dw_pt.x) < 1e-12
        assert abs(r.geometry.y - dw_pt.y) < 1e-12


def test_save_geojson_roundtrip(pop, tmp_path):
    dom_path, ind_path = save_geojson(pop.domicilios, pop.individuos, tmp_path / "pop.geojson")
    dom = gpd.read_file(dom_path)
    ind = gpd.read_file(ind_path)
    assert len(dom) == len(pop.domicilios)
    assert len(ind) == len(pop.individuos)
    assert dom.crs.to_epsg() == 4326
    assert {"tipo", "especie", "qtd_mrdrs"} <= set(dom.columns)
    assert {"sexo", "idade", "cor"} <= set(ind.columns)


def test_save_html_interactive(pop, tmp_path):
    path = save_html(pop.domicilios, pop.individuos, tmp_path / "pop.html", title="Teste")
    content = path.read_text(encoding="utf-8")
    assert "leaflet" in content.lower()
    assert '"dom"' in content and '"ind"' in content
    assert "Teste" in content
    # dwellings and persons are both present
    assert content.count('"lat"') >= len(pop.domicilios) + len(pop.individuos)


def test_save_html_sampling(pop, tmp_path):
    path = save_html(
        pop.domicilios, pop.individuos, tmp_path / "small.html",
        max_persons=5, max_dwellings=5,
    )
    content = path.read_text(encoding="utf-8")
    assert "amostra" in content
    assert content.count('"lat"') == 10  # 5 dwellings + 5 persons


def test_save_population_dispatch(pop, tmp_path):
    result = pop.save_population(tmp_path / "viz.html")
    assert str(result).endswith("viz.html")
    assert (tmp_path / "viz.html").exists()
    dom_path, ind_path = pop.save_population(tmp_path / "viz.geojson")
    assert str(dom_path).endswith(".domicilios.geojson")
    assert str(ind_path).endswith(".individuos.geojson")
