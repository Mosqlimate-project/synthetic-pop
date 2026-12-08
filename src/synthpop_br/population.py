"""High-level orchestration: the :class:`SyntheticPopulation` facade."""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from synthpop_br.config import SynthConfig
from synthpop_br.data.aggregates import Aggregates, load_aggregates
from synthpop_br.data.cnefe import CnefeData, load_cnefe
from synthpop_br.data.mesh import load_mesh
from synthpop_br.households import (
    SimulationStats,
    assign_residents,
    build_dwellings,
    finalize,
)
from synthpop_br.individuals import build_individuals
from synthpop_br.io.formats import save_gpkg, save_parquet
from synthpop_br.io.spatialite import SpatialDatabaseManager
from synthpop_br.io.viz import save_geojson, save_html
from synthpop_br.validation import ValidationReport, validate_population

LOG = logging.getLogger(__name__)


class SyntheticPopulation:
    """Generate a synthetic population for a Brazilian municipality.

    The API is backwards compatible with the legacy ``SymPop.SyntheticPopulation``:

    >>> sympop = SyntheticPopulation(demografia, alfabetizacao, cor_raca, domicilio)
    >>> sympop.generate_population("Oiapoque", mesh_path, cnefe_path, seed=97)
    >>> sympop.save_population("oiapoque.gpkg")

    New-style keyword arguments are also supported; see :meth:`__init__`.
    """

    def __init__(
        self,
        agg_demografia: str | Path,
        agg_alfabetizacao: str | Path,
        agg_cor: str | Path,
        agg_domicilio: str | Path,
        config: SynthConfig | None = None,
    ):
        self.config = config or SynthConfig()
        self.aggregates: Aggregates = load_aggregates(
            agg_demografia, agg_alfabetizacao, agg_cor, agg_domicilio
        )
        # legacy-compatible attributes
        self.agg_demografia = self.aggregates.demografia.counts.assign(
            COD_setor=self.aggregates.demografia.codes.values
        )
        self.agg_alfabetizacao = self.aggregates.alfabetizacao.adult_race.counts
        self.agg_cor = self.aggregates.cor.counts
        self.agg_domicilio = self.aggregates.domicilio

        self.setores: gpd.GeoDataFrame | None = None
        self.CNEFE: CnefeData | None = None
        self.individuos: pd.DataFrame | None = None
        self.domicilios: gpd.GeoDataFrame | None = None
        self.simulados_df: pd.DataFrame | None = None
        self.sector_data: pd.DataFrame | None = None
        self.stats: SimulationStats | None = None
        self.report: ValidationReport | None = None

    # ------------------------------------------------------------------
    def generate_population(self, municipio: str, malha: str, cnefe: str, seed: int | None = None):
        """Generate the synthetic population of one municipality.

        Args:
            municipio: municipality name (``NM_MUN`` in the mesh).
            malha: path to the state census-tract mesh (shapefile/geopackage).
            cnefe: path to the municipality CNEFE CSV.
            seed: optional seed overriding ``config.seed``.
        """
        if seed is not None:
            self.config.seed = seed
        rngs = self.config.stage_rngs(refresh=True)

        mesh = load_mesh(malha, municipio=municipio)
        LOG.info("Mesh loaded: %d census tracts found for %s", len(mesh), municipio)

        demo_counts, _ = self.aggregates.demografia.aligned_to(mesh["CD_SETOR"])
        sector_data = mesh.copy()
        for col in demo_counts.columns:
            sector_data[col] = demo_counts[col].to_numpy()
        # household aggregates (dwelling counts and resident-composition counts)
        dom_counts = self.aggregates.domicilio.set_index("COD_setor").reindex(
            mesh["CD_SETOR"]
        )
        for col in dom_counts.columns:
            sector_data[col] = dom_counts[col].fillna(0).to_numpy(dtype=np.int64)
        self.sector_data = sector_data
        self.setores = mesh

        self.CNEFE = load_cnefe(cnefe)
        LOG.info("CNEFE loaded: %d address records", len(self.CNEFE.codes))

        self.individuos = build_individuals(
            sector_data, self.aggregates.alfabetizacao, self.aggregates.cor,
            rngs["individuals"], self.config,
        )
        LOG.info("Generated %d individuals", len(self.individuos))

        domicilios, simulados = build_dwellings(
            sector_data, self.CNEFE, rngs["dwellings"], self.config
        )
        self.simulados_df = simulados
        LOG.info("Generated %d dwellings (%d simulated coordinates)",
                 len(domicilios), len(simulados))

        domicilios, pessoas, stats = assign_residents(
            domicilios, self.individuos, sector_data, rngs["residents"], self.config
        )
        self.stats = stats
        domicilios, pessoas = finalize(
            domicilios, pessoas, sector_data, self.CNEFE, simulados
        )
        self.domicilios = domicilios
        self.individuos = pessoas
        LOG.info(
            "Population generated: %d persons, %d dwellings (%d type reconciliations, "
            "%d overflow placements)",
            len(pessoas), len(domicilios), stats.reconciled_tipo, stats.overflow_assignments,
        )
        return self

    # ------------------------------------------------------------------
    def validate(self) -> ValidationReport:
        """Validate the generated population against the census marginals."""
        if self.individuos is None or self.domicilios is None:
            raise RuntimeError("Call generate_population() before validate()")
        self.report = validate_population(
            self.domicilios, self.individuos, self.sector_data
        )
        return self.report

    # ------------------------------------------------------------------
    def save_population(
        self,
        databasePath: str | Path,
        new_database: bool = True,
        format: str | None = None,
    ) -> str | tuple[str, str]:
        """Persist the generated population.

        Format resolution (explicit ``format`` wins, then file extension):

        * ``"gpkg"`` / ``.gpkg`` — single GeoPackage (dwellings + persons);
        * ``"parquet"`` / ``.parquet`` — GeoParquet + Parquet pair;
        * ``"geojson"`` / ``.geojson`` — GeoJSON pair for desktop GIS
          (QGIS, uMap, kepler.gl...);
        * ``"html"`` / ``.html`` — self-contained interactive Leaflet map;
        * ``"spatialite"`` — legacy SpatiaLite database.

        The legacy two-argument call ``save_population(path, new_database)``
        keeps working: unknown extensions fall back to SpatiaLite.
        """
        if self.domicilios is None or self.individuos is None:
            raise RuntimeError("Call generate_population() before save_population()")

        fmt = format
        if fmt is None:
            suffix = Path(databasePath).suffix.lower()
            fmt = {
                ".gpkg": "gpkg",
                ".geoparquet": "parquet",
                ".parquet": "parquet",
                ".geojson": "geojson",
                ".html": "html",
            }.get(suffix, "spatialite")

        if fmt == "gpkg":
            return str(save_gpkg(self.domicilios, self.individuos, databasePath))
        if fmt == "parquet":
            dom, ind = save_parquet(self.domicilios, self.individuos, databasePath)
            return str(dom), str(ind)
        if fmt == "geojson":
            dom, ind = save_geojson(self.domicilios, self.individuos, databasePath)
            return str(dom), str(ind)
        if fmt == "html":
            return str(save_html(self.domicilios, self.individuos, databasePath))
        if fmt == "spatialite":
            return self._save_spatialite(databasePath, new_database)
        raise ValueError(f"Unknown format {fmt!r}; expected gpkg, parquet, geojson, html or spatialite")

    def _save_spatialite(self, databasePath: str | Path, new_database: bool) -> str:
        db = SpatialDatabaseManager(databasePath)
        try:
            if new_database:
                db.create_database()
                db.create_tables(force=True)
            else:
                if not db.validate_database():
                    raise ValueError(
                        "Database is not a valid SpatiaLite database; "
                        "check it before saving the population"
                    )
                if not db.tables_ok():
                    raise ValueError(
                        "Tables are missing or have an unexpected schema; "
                        "check them before saving the population"
                    )
            db.insert_domicilios(self.domicilios)
            db.insert_individuos(self.individuos)
        finally:
            db.close()
        return str(databasePath)

    # ------------------------------------------------------------------
    # Legacy-compatible pieces
    # ------------------------------------------------------------------
    @property
    def individuos_df(self) -> pd.DataFrame:
        return self.individuos

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"SyntheticPopulation(seed={self.config.seed}, "
            f"persons={len(self.individuos) if self.individuos is not None else 0}, "
            f"dwellings={len(self.domicilios) if self.domicilios is not None else 0})"
        )
