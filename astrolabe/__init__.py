"""Astrolabe Protocol: analog computation plates vs. digital computation.

Research toy / simulation.  See ``astrolabe.core`` for conventions and the
documented cost model.
"""

from .core import (
    COARSE_STEP_DEG,
    DIGITAL_QUERY_TICKS,
    FINE_PLATE_SWAP_TICKS,
    FINE_STEP_DEG,
    LAZY_SWAP_THRESHOLD_DEG,
    PLATE_LOOKUP_TICKS,
    PLATE_SWAP_TICKS,
    POLICIES,
    SCENARIOS,
    Plate,
    exact_alt_az,
    run_benchmark,
    run_simulation,
    stereographic_inverse,
    stereographic_project,
)

__all__ = [
    "COARSE_STEP_DEG",
    "DIGITAL_QUERY_TICKS",
    "FINE_PLATE_SWAP_TICKS",
    "FINE_STEP_DEG",
    "LAZY_SWAP_THRESHOLD_DEG",
    "PLATE_LOOKUP_TICKS",
    "PLATE_SWAP_TICKS",
    "POLICIES",
    "SCENARIOS",
    "Plate",
    "exact_alt_az",
    "run_benchmark",
    "run_simulation",
    "stereographic_inverse",
    "stereographic_project",
]
