"""End-to-end tests of the synthesis pipeline on the fixture municipality."""

from __future__ import annotations

import pandas as pd

from synthpop_br.codes import HOUSEHOLD_BLOCKS, SEX_AGE_COLUMNS
from tests.conftest import (
    ADULT_RACE_COUNTS,
    DEMOGRAPHIA_COUNTS,
    KID_RACE_COUNTS,
    LITERACY_COUNTS,
    SECTOR_A,
    SECTOR_C,
    SECTORS,
)


def _sector_marginals(individuos, sector_data, sector):
    row = sector_data[sector_data["CD_SETOR"] == sector].iloc[0]
    sel = individuos[individuos["cod_setor"] == sector]
    for band in SEX_AGE_COLUMNS:
        n = int(((sel["sexo"] == band[0]) & (sel["faixa_etaria"] == band[1:])).sum())
        assert n == int(row[band]), (
            f"{sector}/{band}: generated {n}, census {int(row[band])}"
        )


def test_sex_age_marginals_exact(pop):
    individuos, sector_data = pop.individuos, pop.sector_data
    for sector in SECTORS:
        _sector_marginals(individuos, sector_data, sector)


def test_every_person_has_a_home(pop):
    assert pop.individuos["id_domicilio"].notna().all()


def test_race_marginals_match_aggregates(pop):
    ind = pop.individuos
    # adults 15+ per sector: race totals must match the alfabetizacao table
    for sector, expected in ADULT_RACE_COUNTS.items():
        sel = ind[(ind["cod_setor"] == sector) & (ind["idade"] >= 15)]
        for race in "ABCDE":
            got = int((sel["cor"] == race).sum())
            exp = sum(v for k, v in expected.items() if k.endswith(f"_{race}"))
            assert got == exp, f"{sector} race {race}: {got} != {exp}"
    # kids 0-9
    for sector, expected in KID_RACE_COUNTS.items():
        sel = ind[(ind["cod_setor"] == sector) & (ind["faixa_etaria"].isin(["0a", "0b"]))]
        for prefix in ("M0", "F0"):
            sex = "M" if prefix == "M0" else "F"
            for race in "ABCDE":
                got = int(((sel["cor"] == race) & (sel["sexo"] == sex)).sum())
                exp = expected.get(f"{prefix}_{race}", 0)
                assert got == exp, f"{sector} kid {prefix} race {race}: {got} != {exp}"


def test_literacy_counts_match(pop):
    ind = pop.individuos
    for sector, table in LITERACY_COUNTS.items():
        sel = ind[ind["cod_setor"] == sector]
        groups = {"g1": ("1b", "2a", "2b"), "g2": ("3", "4", "5"), "g3": ("6", "7")}
        for (g, race), (n_s, n_n) in table.items():
            pool = sel[sel["faixa_etaria"].isin(groups[g]) & (sel["cor"] == race)]
            assert int((pool["alfabetizacao"] == "N").sum()) == n_n
            assert int((pool["alfabetizacao"] == "S").sum()) == n_s


def test_ages_within_bands(pop):
    ind = pop.individuos
    ages, bands = ind["idade"].to_numpy(), ind["faixa_etaria"].to_numpy()
    for band, lo, hi in (("0a", 0, 5), ("0b", 5, 10), ("1a", 10, 15), ("1b", 15, 20),
                         ("3", 30, 40), ("7", 70, 80)):
        sel = bands == band
        assert (ages[sel] >= lo).all() and (ages[sel] < hi).all()


def test_dwelling_totals_and_species(pop):
    dom, sector_data = pop.domicilios, pop.sector_data
    for sector in SECTORS:
        row = sector_data[sector_data["CD_SETOR"] == sector].iloc[0]
        sel = dom[dom["cod_setor"] == sector]
        for tipo in ("permanente", "improvisado", "coletivo"):
            got = int((sel["tipo"] == tipo).sum())
            exp = int(row[HOUSEHOLD_BLOCKS[tipo]["total"]])
            assert got == exp, f"{sector}/{tipo}: {got} != {exp}"
    # species totals for sector A permanent dwellings
    sel = dom[(dom["cod_setor"] == SECTOR_A) & (dom["tipo"] == "permanente")]
    assert (sel["especie"] == "casa").sum() == 3
    assert (sel["especie"] == "vila").sum() == 1
    assert (sel["especie"] == "ap").sum() == 1
    assert (sel["especie"] == "outros").sum() == 1


def test_cnefe_addresses_take_priority(pop):
    dom = pop.domicilios
    cnefe_dom = dom[dom["fonte"] == "CNEFE"]
    assert len(cnefe_dom) == 4  # 2 casa + 1 ap in A, 1 casa in B
    # the address outside every polygon must never appear
    assert "1000005" not in set(cnefe_dom["endereco"].dropna())
    # CNEFE dwellings must carry their locality
    assert (cnefe_dom["localidade"] == "Centro").sum() == 3
    assert (cnefe_dom["localidade"] == "Lagoa").sum() == 1


def test_simulated_points_inside_polygons(pop):
    dom = pop.domicilios
    sim = dom[dom["fonte"] == "simulados"]
    assert len(sim) > 0
    mesh = pop.setores.set_index("CD_SETOR")
    for r in sim.itertuples(index=False):
        minx, miny, maxx, maxy = mesh.loc[r.cod_setor].geometry.bounds
        assert minx <= r.localizacao.x <= maxx
        assert miny <= r.localizacao.y <= maxy


def test_dwellings_have_valid_size_classes(pop):
    dom = pop.domicilios
    valid = {f"m{i}" for i in range(1, 11)} | {"sem_num_moradores", "indef"}
    assert set(dom["cls_mrdrs"]) <= valid
    # sector C: improvised dwelling declared m1, collective m10
    c = dom[dom["cod_setor"] == SECTOR_C]
    assert c[c["tipo"] == "improvisado"]["cls_mrdrs"].iloc[0] == "m1"
    assert c[c["tipo"] == "coletivo"]["cls_mrdrs"].iloc[0] == "m10"


def test_validation_report_passes(pop):
    report = pop.validate()
    assert report.ok, str(report)


def test_reproducibility(population_factory):
    p1 = population_factory(seed=123)
    p2 = population_factory(seed=123)
    pd.testing.assert_frame_equal(
        p1.individuos.drop(columns=[], errors="ignore").reset_index(drop=True),
        p2.individuos.reset_index(drop=True),
    )
    pd.testing.assert_frame_equal(
        p1.domicilios.drop(columns=["localizacao"]).reset_index(drop=True),
        p2.domicilios.drop(columns=["localizacao"]).reset_index(drop=True),
    )
    # geometry must match too
    assert p1.domicilios.geometry.equals(p2.domicilios.geometry)


def test_no_population_loss(pop):
    expected = sum(
        sum(DEMOGRAPHIA_COUNTS[s].values()) for s in SECTORS
    )
    assert len(pop.individuos) == expected
