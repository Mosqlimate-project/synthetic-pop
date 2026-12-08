"""Deprecated shim — the code moved to the ``synthpop_br`` package.

Kept so that ``from SymPop import SyntheticPopulation`` keeps working (e.g.
older notebooks). New code should import from ``synthpop_br`` instead.
"""

from synthpop_br import SynthConfig, SyntheticPopulation  # noqa: F401

__all__ = ["SyntheticPopulation", "SynthConfig"]
