"""Loaders for IBGE aggregate tables, CNEFE and census-tract meshes."""

from synthpop_br.data.aggregates import (
    AggregateTable,
    load_aggregates,
    load_alfabetizacao,
    load_cor,
    load_demografia,
    load_domicilio,
)
from synthpop_br.data.cnefe import CnefeData, load_cnefe
from synthpop_br.data.mesh import load_mesh

__all__ = [
    "AggregateTable",
    "CnefeData",
    "load_aggregates",
    "load_cor",
    "load_demografia",
    "load_domicilio",
    "load_alfabetizacao",
    "load_cnefe",
    "load_mesh",
]
