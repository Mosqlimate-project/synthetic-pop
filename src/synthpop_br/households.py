"""Dwelling synthesis and person-to-dwelling assignment.

Dwellings come from CNEFE real addresses where available; the remainder is
simulated inside the tract polygon (optionally weighted by a population
raster). Persons are then assigned to dwellings so that household-size and
resident-composition marginals match the aggregate table.

The legacy implementation re-scanned the whole CNEFE frame per sector per
species (4-5 full scans each) and filtered points row-wise; here CNEFE is
grouped by sector once and filtered vectorized.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import contains_xy
from shapely.geometry import Point

from synthpop_br.codes import (
    CNEFE_ESPECIE,
    CNEFE_PERMANENT_SPECIES,
    HOUSEHOLD_BLOCKS,
    PARENTING_AGE_RANGE,
    PERSON_TYPE_VARS_BY_TIPO,
)
from synthpop_br.config import SynthConfig
from synthpop_br.data.cnefe import CnefeData
from synthpop_br.geometry import RasterDensitySampler, points_in_polygon

LOG = logging.getLogger(__name__)

DWELLING_TYPES = ("permanente", "improvisado", "coletivo")
TIPO_CODES = {"permanente": 0, "improvisado": 1, "coletivo": 2}
TIPO_NAMES = np.array(list(DWELLING_TYPES), dtype=object)
SIZE_CLASSES = [f"m{i}" for i in range(1, 11)] + ["sem_num_moradores"]
SEM_NUM_MORADORES = "sem_num_moradores"

# Final dwelling schema (matches the SpatiaLite table and GeoPackage layer)
DOMICILIO_COLUMNS = [
    "domicilio", "cod_setor", "uf", "regiao", "municipio", "distrito", "subdist",
    "bairro", "aglomerado", "localidade", "situacao", "fonte", "endereco", "tipo",
    "especie", "cls_mrdrs", "qtd_mrdrs",
]
INDIVIDUO_COLUMNS = [
    "individuo", "cod_setor", "sexo", "idade", "cor", "alfabetizacao",
    "tipo_domicilio", "id_domicilio",
]


@dataclass
class SimulationStats:
    """Bookkeeping produced while wiring persons into dwellings."""

    persons: int = 0
    dwellings: int = 0
    reconciled_tipo: int = 0
    reconciled_home: int = 0
    overflow_assignments: int = 0
    homeless_persons: int = 0


class _SimRegistry:
    """Registry of simulated dwelling coordinates with per-group ids."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self._counts: dict[tuple, int] = {}

    def add(self, cod_setor: str, tipo: str, especie: str, x: float, y: float) -> int:
        key = (cod_setor, tipo, especie)
        idx = self._counts.get(key, 0)
        self._counts[key] = idx + 1
        self.rows.append(
            {"cod_setor": cod_setor, "tipo": tipo, "especie": especie, "id": idx,
             "x": x, "y": y}
        )
        return idx

    def dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(
            self.rows, columns=["cod_setor", "tipo", "especie", "id", "x", "y"]
        )


def _sector_addresses(
    sector_data: pd.DataFrame, cnefe: CnefeData
) -> list[dict[tuple[int, int], np.ndarray]]:
    """CNEFE record positions per sector, filtered to each polygon, grouped by
    (COD_ESPECIE, COD_TIPO_ESPECI)."""
    pos_by_sector = cnefe.positions_by_sector()
    out: list[dict[tuple[int, int], np.ndarray]] = []
    geoms = sector_data.geometry.to_numpy()
    for o in range(len(sector_data)):
        positions = pos_by_sector.get(sector_data["CD_SETOR"].iloc[o])
        groups: dict[tuple[int, int], np.ndarray] = {}
        if positions is not None and len(positions):
            inside = np.flatnonzero(
                contains_xy(geoms[o], cnefe.x[positions], cnefe.y[positions])
            )
            positions = positions[inside]
            if len(positions):
                esp = cnefe.especie[positions]
                tps = cnefe.tipo_especie[positions]
                order = np.lexsort((tps, esp))
                pos_sorted = positions[order]
                esp, tps = esp[order], tps[order]
                boundaries = np.flatnonzero((esp[1:] != esp[:-1]) | (tps[1:] != tps[:-1])) + 1
                starts = np.concatenate([[0], boundaries])
                for key, chunk in zip(
                    zip(esp[starts], tps[starts], strict=True),
                    np.split(pos_sorted, boundaries),
                    strict=True,
                ):
                    groups[(int(key[0]), int(key[1]))] = chunk
        out.append(groups)
    return out


def _count_arrays(sector_data: pd.DataFrame, columns: list[str]) -> dict[str, np.ndarray]:
    """Extract count columns as aligned int arrays once (zeros when absent)."""
    n = len(sector_data)
    out = {}
    for col in columns:
        if col in sector_data.columns:
            out[col] = sector_data[col].to_numpy(dtype=np.int64)
        else:  # partial aggregate tables
            out[col] = np.zeros(n, dtype=np.int64)
    return out


def _size_class_pool(counts: dict[str, np.ndarray], o: int, block: dict) -> np.ndarray:
    """Dwelling-size class pool for a sector (labels repeated by counts)."""
    labels: list[str] = []
    for var, label in block["residents"].items():
        labels.extend([label] * int(counts[var][o]))
    n_total = int(counts[block["total"]][o])
    n_sem = n_total - len(labels)
    if n_sem > 0:
        labels.extend([SEM_NUM_MORADORES] * n_sem)
    elif n_sem < 0:
        LOG.warning("Sector %d: resident counts exceed dwelling total", o)
    return np.array(labels, dtype=object)


def _species_pool(counts: dict[str, np.ndarray], o: int, block: dict) -> np.ndarray:
    """Species labels repeated by aggregate counts ('diff' -> 'outros')."""
    labels: list[str] = []
    for var, name in block["species"].items():
        labels.extend([name] * int(counts[var][o]))
    n_diff = int(counts[block["total"]][o]) - len(labels)
    if n_diff > 0:
        labels.extend(["outros"] * n_diff)
    return np.array(labels, dtype=object)


def _assign_size_classes(
    n_rows: int, counts: dict[str, np.ndarray], o: int, block: dict, rng: np.random.Generator
) -> np.ndarray:
    """Sample dwelling-size classes for ``n_rows`` dwellings of one sector."""
    if n_rows == 0:
        return np.array([], dtype=object)
    pool = _size_class_pool(counts, o, block)
    if len(pool) == 0:
        LOG.warning("Sector %d: no size classes in aggregates; using 'indef'", o)
        return np.full(n_rows, "indef", dtype=object)
    if len(pool) < n_rows:
        LOG.warning(
            "Sector %d: %d dwellings but %d size classes; padding with '%s'",
            o, n_rows, len(pool), SEM_NUM_MORADORES,
        )
        pool = np.concatenate(
            [pool, np.full(n_rows - len(pool), SEM_NUM_MORADORES, dtype=object)]
        )
    return rng.choice(pool, size=n_rows, replace=False)


def _available_addresses(
    addr: dict[tuple[int, int], np.ndarray],
    used_positions: set[int],
    keys: list[tuple[int, int]],
) -> np.ndarray:
    """CNEFE positions for the given (especie, tipo) keys, minus used ones."""
    parts = [addr[k] for k in keys if k in addr]
    if not parts:
        return np.empty(0, dtype=np.int64)
    out = np.concatenate(parts)
    if used_positions:
        out = out[~np.isin(out, np.array(sorted(used_positions)))]
    return out


def build_dwellings(
    sector_data: pd.DataFrame,
    cnefe: CnefeData,
    rng: np.random.Generator,
    cfg: SynthConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate the dwelling table for every sector in ``sector_data``.

    Returns:
        (domicilios, simulados): the dwelling table (``cod_setor, tipo,
        especie, fonte, endereco, cls_mrdrs, _owner, domicilio``) and the
        registry of simulated coordinates (``cod_setor, tipo, especie, id, x,
        y``).
    """
    sampler: RasterDensitySampler | None = None
    if cfg.dwelling_placement == "worldpop":
        if cfg.worldpop_raster is None:
            raise ValueError("dwelling_placement='worldpop' requires config.worldpop_raster")
        sampler = RasterDensitySampler(cfg.worldpop_raster)

    def sample_points(geom, n: int) -> np.ndarray:
        if sampler is not None:
            return sampler.sample(geom, n, rng, cfg)
        return points_in_polygon(geom, n, rng, cfg.overestimate)

    addresses = _sector_addresses(sector_data, cnefe)
    geoms = sector_data.geometry.to_numpy()
    sim = _SimRegistry()
    dom_rows: list[dict] = []
    codes = sector_data["CD_SETOR"].to_numpy(dtype=str)

    # extract all aggregate count columns once (fast per-sector array access)
    needed: set[str] = set()
    for block in HOUSEHOLD_BLOCKS.values():
        needed |= set(block["residents"]) | set(block["species"]) | {block["total"]}
    counts = _count_arrays(sector_data, sorted(needed))

    def emit(
        o: int,
        tipo: str,
        positions: np.ndarray,
        n: int,
        species: np.ndarray,
        used_positions: set[int],
    ) -> list[dict]:
        """Emit ``n`` dwellings: CNEFE rows first, simulated rows for the rest."""
        cod_setor = codes[o]
        geom = geoms[o]
        rows: list[dict] = []
        n_cnefe = min(n, len(positions))
        chosen = rng.choice(positions, size=n_cnefe, replace=False) if n_cnefe else positions[:0]
        deficit = n - n_cnefe
        points = sample_points(geom, deficit) if deficit > 0 else np.empty((0, 2))
        sim_counter = 0
        for i in range(n):
            especie_i = species[i]
            if i < n_cnefe:
                pos = int(chosen[i])
                used_positions.add(pos)
                rows.append(
                    {"cod_setor": cod_setor, "tipo": tipo, "especie": especie_i,
                     "fonte": "CNEFE", "endereco": int(cnefe.endereco[pos]), "_owner": o}
                )
            else:
                sim_id = sim.add(cod_setor, tipo, especie_i, points[sim_counter, 0], points[sim_counter, 1])
                rows.append(
                    {"cod_setor": cod_setor, "tipo": tipo, "especie": especie_i,
                     "fonte": "simulados", "endereco": None, "_owner": o}
                )
                rows[-1]["sim_id"] = sim_id
                sim_counter += 1
        return rows

    for o in range(len(sector_data)):
        cod_setor = codes[o]
        addr = addresses[o]
        used_positions: set[int] = set()

        def available(keys: list[tuple[int, int]], _addr=addr, _used=used_positions) -> np.ndarray:
            return _available_addresses(_addr, _used, keys)

        # ---------------- permanent dwellings ----------------
        block = HOUSEHOLD_BLOCKS["permanente"]
        species_counts = {name: int(counts[var][o]) for var, name in block["species"].items()}
        permanent_rows: list[dict] = []
        for cnefe_tipo, especie_name in sorted(CNEFE_PERMANENT_SPECIES.items()):
            n = species_counts.get(especie_name, 0)
            if n == 0:
                continue
            key = (CNEFE_ESPECIE["permanente"], cnefe_tipo)
            species = np.full(n, especie_name, dtype=object)
            permanent_rows.extend(
                emit(o, "permanente", available([key]), n, species, used_positions)
            )
        diff = int(counts[block["total"]][o]) - sum(species_counts.values())
        if diff > 0:
            species = np.full(diff, "outros", dtype=object)
            keys = [(CNEFE_ESPECIE["permanente"], t) for t in CNEFE_PERMANENT_SPECIES]
            permanent_rows.extend(
                emit(o, "permanente", available(keys), diff, species, used_positions)
            )
        n_perm = len(permanent_rows)
        if n_perm:
            classes = _assign_size_classes(n_perm, counts, o, block, rng)
            for r, cls in zip(permanent_rows, classes, strict=True):
                r["cls_mrdrs"] = cls
            dom_rows.extend(permanent_rows)

        # ---------------- improvised dwellings ----------------
        block = HOUSEHOLD_BLOCKS["improvisado"]
        n_imp = int(counts[block["total"]][o])
        if n_imp > 0:
            species_pool = _species_pool(counts, o, block)
            if len(species_pool) < n_imp:
                LOG.warning("Sector %s: improvised species pool smaller than total", cod_setor)
                species_pool = np.concatenate(
                    [species_pool, np.full(n_imp - len(species_pool), "outros", dtype=object)]
                )
            species = rng.choice(species_pool, size=n_imp, replace=False)
            improvised_rows = emit(
                o, "improvisado", np.empty(0, dtype=np.int64), n_imp, species, set()
            )
            classes = _assign_size_classes(n_imp, counts, o, block, rng)
            for r, cls in zip(improvised_rows, classes, strict=True):
                r["cls_mrdrs"] = cls
            dom_rows.extend(improvised_rows)

        # ---------------- collective dwellings ----------------
        block = HOUSEHOLD_BLOCKS["coletivo"]
        n_col = int(counts[block["total"]][o])
        if n_col > 0:
            species_pool = _species_pool(counts, o, block)
            if len(species_pool) < n_col:
                LOG.warning("Sector %s: collective species pool smaller than total", cod_setor)
                species_pool = np.concatenate(
                    [species_pool, np.full(n_col - len(species_pool), "outros", dtype=object)]
                )
            species = rng.choice(species_pool, size=n_col, replace=False)
            keys = [(CNEFE_ESPECIE["coletivo"], t) for t in np.unique(cnefe.tipo_especie) if t >= 0]
            collective_rows = emit(
                o, "coletivo", available([k for k in keys if k in addr]), n_col, species, used_positions
            )
            classes = _assign_size_classes(n_col, counts, o, block, rng)
            for r, cls in zip(collective_rows, classes, strict=True):
                r["cls_mrdrs"] = cls
            dom_rows.extend(collective_rows)

    domicilios = pd.DataFrame(dom_rows)
    if not domicilios.empty:
        domicilios.insert(0, "domicilio", np.arange(len(domicilios), dtype=np.int64))
    return domicilios, sim.dataframe()


def assign_residents(
    domicilios: pd.DataFrame,
    pessoas: pd.DataFrame,
    sector_data: pd.DataFrame,
    rng: np.random.Generator,
    cfg: SynthConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, SimulationStats]:
    """Assign dwelling types and homes to every person.

    With ``cfg.reconcile_population`` enabled no person is left without a home
    unless its sector has no dwellings at all; otherwise the legacy behaviour
    (dropping them later) applies and the count is reported.

    Implementation note: persons and dwellings are sorted by sector once and
    addressed through slice bounds, so the whole assignment is O(n) instead of
    issuing full-table boolean masks per sector (the legacy bottleneck).
    """
    stats = SimulationStats(persons=len(pessoas), dwellings=len(domicilios))
    domicilios = domicilios.copy()
    pessoas = pessoas.copy()

    if domicilios.empty:
        stats.homeless_persons = len(pessoas)
        pessoas["tipo_domicilio"] = None
        pessoas["id_domicilio"] = np.nan
        return domicilios, pessoas, stats

    domicilios["num_moradores_int"] = (
        domicilios["cls_mrdrs"].map({f"m{i}": i for i in range(1, 11)}).fillna(1).astype(int)
    )
    domicilios["mais_moradores"] = domicilios["cls_mrdrs"].isin([SEM_NUM_MORADORES, "m10"])

    n_sectors = len(sector_data)
    n = len(pessoas)

    # ---------------- sorted views ----------------
    order = np.argsort(pessoas["_owner"].to_numpy(), kind="stable")
    inv = np.empty(n, dtype=np.int64)
    inv[order] = np.arange(n)
    owner_s = pessoas["_owner"].to_numpy()[order]
    child_s = pessoas["faixa_etaria"].isin(["0a", "0b"]).to_numpy()[order]
    sexo_s = pessoas["sexo"].eq("M").to_numpy()[order]
    ages_s = pessoas["idade"].to_numpy()[order]
    tipo_codes = np.full(n, -1, dtype=np.int64)  # -1 = unassigned
    home_s = np.full(n, np.nan)
    p_bounds = np.searchsorted(owner_s, np.arange(n_sectors + 1))

    dom_owner = domicilios["_owner"].to_numpy()
    dom_tipo_codes = domicilios["tipo"].map(TIPO_CODES).to_numpy(dtype=np.int64)
    dom_order = np.argsort(dom_owner, kind="stable")
    dom_ids_s = domicilios["domicilio"].to_numpy()[dom_order]
    caps_s = np.maximum(domicilios["num_moradores_int"].to_numpy(), 1)[dom_order]
    mais_s = domicilios["mais_moradores"].to_numpy()[dom_order]
    dom_owner_s = dom_owner[dom_order]
    d_bounds = np.searchsorted(dom_owner_s, np.arange(n_sectors + 1))

    comp_arrays = {
        TIPO_CODES[t]: {
            role: _count_arrays(sector_data, [var])[var]
            for role, var in PERSON_TYPE_VARS_BY_TIPO[t].items()
        }
        for t in DWELLING_TYPES
    }

    # ---------------- 1. dwelling-type assignment ----------------
    for o in range(n_sectors):
        lo, hi = p_bounds[o], p_bounds[o + 1]
        if hi == lo:
            continue
        child_o = child_s[lo:hi]
        sexo_o = sexo_s[lo:hi]
        t_seg = tipo_codes[lo:hi]
        for tcode in TIPO_CODES.values():
            targets = comp_arrays[tcode]
            # children first
            n_child = int(targets["crianca"][o])
            avail = np.flatnonzero(child_o & (t_seg == -1))
            if n_child > 0 and len(avail):
                chosen = rng.choice(avail, size=min(n_child, len(avail)), replace=False)
                t_seg[chosen] = tcode
            # adults by sex; children already typed count towards sex totals
            child_m = int(np.sum(child_o & sexo_o & (t_seg == tcode)))
            child_f = int(np.sum(child_o & ~sexo_o & (t_seg == tcode)))
            for target_key, sex_o, already in (
                ("homem", sexo_o, child_m),
                ("mulher", ~sexo_o, child_f),
            ):
                n_target = int(targets[target_key][o]) - already
                avail = np.flatnonzero(~child_o & sex_o & (t_seg == -1))
                if n_target > 0 and len(avail):
                    chosen = rng.choice(avail, size=min(n_target, len(avail)), replace=False)
                    t_seg[chosen] = tcode
        tipo_codes[lo:hi] = t_seg

    unassigned = np.flatnonzero(tipo_codes == -1)
    if len(unassigned):
        if cfg.reconcile_population:
            for o in range(n_sectors):
                lo, hi = p_bounds[o], p_bounds[o + 1]
                sel_local = np.flatnonzero(tipo_codes[lo:hi] == -1)
                if len(sel_local) == 0:
                    continue
                t_seg = tipo_codes[lo:hi]
                deficits = {}
                for tcode in TIPO_CODES.values():
                    targets = comp_arrays[tcode]
                    target = sum(int(targets[k][o]) for k in ("crianca", "homem", "mulher"))
                    assigned = int(np.sum(t_seg == tcode))
                    deficits[tcode] = target - assigned
                t_seg[sel_local] = max(deficits, key=deficits.get)
                stats.reconciled_tipo += len(sel_local)
            LOG.info("Reconciled dwelling type for %d persons", stats.reconciled_tipo)
        else:
            LOG.warning("%d persons could not be assigned a dwelling type", len(unassigned))

    # ---------------- 2. home assignment ----------------
    def assign_homes(lo: int, hi: int, dlo: int, dhi: int, tcode: int) -> None:
        t_seg = tipo_codes[lo:hi]
        sel = np.arange(lo, hi)[t_seg == tcode]
        if len(sel) == 0:
            return
        if dhi > dlo:
            d_seg = dom_tipo_codes[dlo:dhi]
            dom_sel = dlo + np.flatnonzero(d_seg == tcode)
            if len(dom_sel) == 0:
                dom_sel = np.arange(dlo, dhi)  # any dwelling in the sector
        else:
            dom_sel = np.empty(0, dtype=np.int64)
        if len(dom_sel) == 0:
            stats.homeless_persons += len(sel)
            return
        dwell = dom_ids_s[dom_sel]
        pool = np.repeat(dwell, np.maximum(caps_s[dom_sel] - 1, 0))
        mais_ids = dwell[mais_s[dom_sel]]

        is_child_sel = child_s[sel]
        adults = sel[~is_child_sel]
        first_age: dict[int, int] = {}
        if len(adults) and len(dwell):
            n_first = min(len(dwell), len(adults))
            chosen_dwell = rng.choice(dwell, size=n_first, replace=False)
            chosen_adults = rng.choice(adults, size=n_first, replace=False)
            home_s[chosen_adults] = chosen_dwell
            first_age = dict(
                zip(chosen_dwell.tolist(), ages_s[chosen_adults].tolist(), strict=True)
            )

        rest = sel[np.isnan(home_s[sel])]
        if cfg.family_matching and len(rest):
            kids = rest[child_s[rest]]
            if len(kids):
                parent_dwell = np.array(
                    [d for d in dwell.tolist()
                     if PARENTING_AGE_RANGE[0] <= first_age.get(d, -1) <= PARENTING_AGE_RANGE[1]],
                    dtype=dwell.dtype,
                )
                pool_pref = pool[np.isin(pool, parent_dwell)] if len(parent_dwell) else pool[:0]
                n_place = min(len(kids), len(pool_pref))
                if n_place:
                    home_s[rng.choice(kids, size=n_place, replace=False)] = rng.choice(
                        pool_pref, size=n_place, replace=False
                    )
                rest = rest[np.isnan(home_s[rest])]

        if len(rest) and len(pool):
            n_place = min(len(rest), len(pool))
            home_s[rng.choice(rest, size=n_place, replace=False)] = rng.choice(
                pool, size=n_place, replace=False
            )
            rest = rest[np.isnan(home_s[rest])]

        if len(rest):
            target_pool = mais_ids if len(mais_ids) else dwell
            home_s[rest] = rng.choice(target_pool, size=len(rest), replace=True)
            stats.overflow_assignments += len(rest)
            stats.reconciled_home += len(rest)

    for o in range(n_sectors):
        for tcode in TIPO_CODES.values():
            assign_homes(p_bounds[o], p_bounds[o + 1], d_bounds[o], d_bounds[o + 1], tcode)

    # persons whose sector has no dwellings at all cannot be housed
    stats.homeless_persons = int(np.isnan(home_s).sum())

    # ---------------- write back to the original person order ----------------
    tipo_names = np.full(n, None, dtype=object)
    assigned = tipo_codes >= 0
    tipo_names[assigned] = TIPO_NAMES[tipo_codes[assigned]]
    tipo_out = np.empty(n, dtype=object)
    tipo_out[order] = tipo_names  # sorted -> original positions
    pessoas["tipo_domicilio"] = tipo_out
    home_out = np.empty(n)
    home_out[order] = home_s
    pessoas["id_domicilio"] = home_out
    domicilios["qtd_mrdrs"] = np.bincount(
        home_s[~np.isnan(home_s)].astype(np.int64), minlength=len(domicilios)
    )
    return domicilios, pessoas, stats


def finalize(
    domicilios: pd.DataFrame,
    pessoas: pd.DataFrame,
    sector_data: pd.DataFrame,
    cnefe: CnefeData,
    simulados: pd.DataFrame,
    crs: str = "EPSG:4326",
) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Assemble the final dwelling GeoDataFrame and person table."""
    domicilios = domicilios.copy()

    # CNEFE lookups: endereco -> (x, y, localidade)
    addr_lookup: dict[int, tuple[float, float, object]] = {}
    for i in range(len(cnefe.endereco)):
        addr_lookup.setdefault(
            int(cnefe.endereco[i]), (cnefe.x[i], cnefe.y[i], cnefe.localidade[i])
        )
    sim_lookup: dict[tuple, tuple[float, float]] = {}
    if not simulados.empty:
        for r in simulados.itertuples(index=False):
            sim_lookup[(r.cod_setor, r.tipo, r.especie, r.id)] = (r.x, r.y)

    xs = np.full(len(domicilios), np.nan)
    ys = np.full(len(domicilios), np.nan)
    localidade = np.full(len(domicilios), None, dtype=object)
    for i, r in enumerate(domicilios.itertuples(index=False)):
        if r.fonte == "CNEFE" and r.endereco is not None and pd.notna(r.endereco):
            hit = addr_lookup.get(int(r.endereco))
            if hit:
                xs[i], ys[i], localidade[i] = hit
        elif r.fonte == "simulados":
            hit = sim_lookup.get((r.cod_setor, r.tipo, r.especie, getattr(r, "sim_id", None)))
            if hit:
                xs[i], ys[i] = hit

    missing = np.isnan(xs) | np.isnan(ys)
    if missing.any():
        LOG.warning("Filling %d dwellings without coordinates with sector representative points",
                    missing.sum())
        for i in np.flatnonzero(missing):
            pt = sector_data.iloc[int(domicilios.iloc[i]["_owner"])].geometry.representative_point()
            xs[i], ys[i] = pt.x, pt.y

    setor_attrs = sector_data.set_index("CD_SETOR")
    codes = domicilios["cod_setor"].to_numpy()
    out = pd.DataFrame(
        {
            "domicilio": domicilios["domicilio"].to_numpy(),
            "cod_setor": codes,
            "_owner": domicilios["_owner"].to_numpy(),
            "uf": setor_attrs["NM_UF"].loc[codes].to_numpy(),
            "regiao": setor_attrs["NM_RGINT"].loc[codes].to_numpy(),
            "municipio": setor_attrs["NM_MUN"].loc[codes].to_numpy(),
            "distrito": setor_attrs["NM_DIST"].loc[codes].to_numpy(),
            "subdist": setor_attrs["NM_SUBDIST"].loc[codes].to_numpy(),
            "bairro": setor_attrs["NM_BAIRRO"].loc[codes].to_numpy(),
            "aglomerado": setor_attrs["NM_AGLOM"].loc[codes].to_numpy(),
            "localidade": localidade,
            "situacao": setor_attrs["SITUACAO"].loc[codes].to_numpy(),
            "fonte": domicilios["fonte"].to_numpy(),
            "endereco": [str(int(v)) if pd.notna(v) else None for v in domicilios["endereco"]],
            "tipo": domicilios["tipo"].to_numpy(),
            "especie": domicilios["especie"].to_numpy(),
            "cls_mrdrs": domicilios["cls_mrdrs"].to_numpy(),
            "qtd_mrdrs": domicilios["qtd_mrdrs"].to_numpy(),
        }
    )
    out["localizacao"] = [Point(x, y) for x, y in zip(xs, ys, strict=True)]
    gdf = gpd.GeoDataFrame(out, geometry="localizacao", crs=crs)

    pessoas = pessoas.copy().reset_index(drop=True)
    pessoas["individuo"] = np.arange(len(pessoas), dtype=np.int64)
    pessoas["cod_setor"] = pessoas["cod_setor"].astype(str)
    return gdf, pessoas
