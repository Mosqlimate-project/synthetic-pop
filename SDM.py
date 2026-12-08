"""Deprecated shim — the code moved to ``synthpop_br.io.spatialite``.

Kept so that ``from SDM import SpatialDatabaseManager`` keeps working.
"""

from synthpop_br.io.spatialite import SpatialDatabaseManager  # noqa: F401

__all__ = ["SpatialDatabaseManager"]
