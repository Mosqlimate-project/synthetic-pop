"""Configuration and reproducible RNG management for synthpop-br."""

from __future__ import annotations

from dataclasses import dataclass, field

from numpy.random import Generator, SeedSequence, default_rng

#: Pipeline stages, in execution order. Each stage gets an independent,
#: deterministically spawned random generator so that changing one stage does
#: not shift the random stream of later stages.
STAGES = ("individuals", "dwellings", "residents", "geometry")


@dataclass
class SynthConfig:
    """Knobs controlling population synthesis.

    Attributes:
        seed: Master seed. The same seed (and same inputs) always produces the
            same population.
        age_profile: Within-band age sampling profile. ``"uniform"`` mimics the
            original algorithm; ``"declining"`` (default) draws ages with a
            linearly decreasing weight inside each band, which better matches
            real within-band age pyramids. The open-ended 80+ band always uses
            an exponential tail.
        dwelling_placement: ``"uniform"`` samples simulated dwellings uniformly
            inside the tract polygon; ``"worldpop"`` weights samples by a
            WorldPop population raster (requires the ``worldpop`` extra and
            ``worldpop_raster`` to be set).
        worldpop_raster: Path to a GeoTIFF population density raster (e.g. the
            WorldPop 1 km Brazil product).
        family_matching: When placing children into dwellings, prefer
            dwellings whose first resident is an adult of typical parenting
            age (25-59).
        reconcile_population: Guarantee that every generated person is assigned
            a dwelling, reconciling inconsistent aggregates instead of
            silently dropping persons (the legacy behaviour).
        overestimate: Safety factor for rejection-sampling batch sizes.
    """

    seed: int = 97
    age_profile: str = "declining"
    dwelling_placement: str = "uniform"
    worldpop_raster: str | None = None
    family_matching: bool = True
    reconcile_population: bool = True
    overestimate: float = 1.3
    _rngs: dict[str, Generator] = field(default_factory=dict, repr=False, compare=False)

    def stage_rngs(self, refresh: bool = False) -> dict[str, Generator]:
        """Return one :class:`~numpy.random.Generator` per pipeline stage.

        Generators are spawned from a :class:`~numpy.random.SeedSequence` so
        each stage has an independent, reproducible stream.
        """
        if refresh or not self._rngs:
            children = SeedSequence(self.seed).spawn(len(STAGES))
            self._rngs = dict(
                zip(STAGES, (default_rng(child) for child in children), strict=True)
            )
        return self._rngs

    def rng(self, stage: str) -> Generator:
        """Return the generator for a given stage."""
        rngs = self.stage_rngs()
        if stage not in rngs:
            raise KeyError(f"Unknown stage {stage!r}; expected one of {STAGES}")
        return rngs[stage]
