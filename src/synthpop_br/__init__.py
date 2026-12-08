"""synthpop-br: synthetic population generator for Brazil (IBGE Census 2022)."""

from synthpop_br.config import SynthConfig
from synthpop_br.data.aggregates import load_aggregates
from synthpop_br.data.cnefe import load_cnefe
from synthpop_br.data.mesh import load_mesh
from synthpop_br.households import SimulationStats
from synthpop_br.io.spatialite import SpatialDatabaseManager
from synthpop_br.io.viz import persons_as_points, save_geojson, save_html
from synthpop_br.population import SyntheticPopulation
from synthpop_br.validation import ValidationReport, validate_population

__version__ = "0.1.0"

__all__ = [
    "SyntheticPopulation",
    "SynthConfig",
    "SimulationStats",
    "ValidationReport",
    "validate_population",
    "load_aggregates",
    "load_cnefe",
    "load_mesh",
    "SpatialDatabaseManager",
    "save_geojson",
    "save_html",
    "persons_as_points",
    "__version__",
]
