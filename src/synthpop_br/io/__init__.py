"""Output writers: GeoPackage, Parquet, GeoJSON, interactive HTML and SpatiaLite."""

from synthpop_br.io.formats import save_gpkg, save_parquet
from synthpop_br.io.spatialite import SpatialDatabaseManager
from synthpop_br.io.viz import persons_as_points, save_geojson, save_html

__all__ = [
    "save_gpkg",
    "save_parquet",
    "save_geojson",
    "save_html",
    "persons_as_points",
    "SpatialDatabaseManager",
]
