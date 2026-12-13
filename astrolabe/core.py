"""Astrolabe Protocol core: exact astronomy, stereographic projection,
precomputed latitude plates, and a deterministic policy simulation.

Research toy / simulation.  Standard library only.

Conventions
-----------
* Latitudes and declinations are in degrees, north positive.
* Hour angle is in degrees, zero on the meridian and positive westward
  (afternoon), so a body rising in the east has a negative hour angle.
* Altitude is in degrees in [-90, 90]; azimuth is measured from north,
  eastward, in [0, 360).  At the zenith/nadir (and, in the limit, at the
  geographic poles) azimuth is geometrically undefined; the formulae
  below return whatever ``atan2`` yields there (0.0 at the exact zenith
  for the usual inputs), which callers should not over-interpret.
* Stereographic projection (local horizon form): with zenith distance
  ``z = 90 - alt``, the radius is ``r = tan(z / 2)``.  The zenith maps to
  ``r = 0``, the horizon to ``r = 1``, and the nadir to infinity.  The
  plane axes are ``x = r * sin(az)`` (east positive) and
  ``y = r * cos(az)`` (north positive).  This is the horizon-coordinate
  analogue of the classical astrolabe projection from the south celestial
  pole onto the equatorial plane: a sphere projected from the point
  antipodal to the centre of the plate.  The inverse is exact (up to
  floating-point rounding), except that azimuth at ``r = 0`` is reported
  as 0.0 by convention.

Cost model (invented constants, in abstract "ticks")
----------------------------------------------------
* Digital (exact trig) query: 10 ticks.
* Plate lookup: 1 tick.
* Plate swap: 40 ticks (fine 2.5-degree plate: 90 ticks).
* Plate build: ``node_count / 100`` ticks, charged once per distinct
  latitude plate actually created during a simulation.  Reinstalling a
  previously built (cached) plate costs a swap but not a rebuild.
* Installing the very first plate is not counted as a swap.

These constants are a model, not a measurement: they exist so the
trade-off (cheap lookups vs. build/swap overhead vs. interpolation and
wrong-plate error) can be measured inside the simulation.
"""

from __future__ import annotations

import math
import random

__all__ = [
    "DIGITAL_QUERY_TICKS",
    "PLATE_LOOKUP_TICKS",
    "PLATE_SWAP_TICKS",
    "FINE_PLATE_SWAP_TICKS",
    "COARSE_STEP_DEG",
    "FINE_STEP_DEG",
    "LAZY_SWAP_THRESHOLD_DEG",
    "POLICIES",
    "SCENARIOS",
    "exact_alt_az",
    "stereographic_project",
    "stereographic_inverse",
    "Plate",
    "run_simulation",
    "run_benchmark",
]

# --- Documented cost-model constants (ticks; invented, see module docs) ---
DIGITAL_QUERY_TICKS = 10
PLATE_LOOKUP_TICKS = 1
PLATE_SWAP_TICKS = 40
FINE_PLATE_SWAP_TICKS = 90
BUILD_TICKS_PER_NODE = 1.0 / 100.0

COARSE_STEP_DEG = 5.0
FINE_STEP_DEG = 2.5
LAZY_SWAP_THRESHOLD_DEG = 15.0

POLICIES = ("digital", "astrolabe", "astrolabe_fine", "astrolabe_lazy")
SCENARIOS = (
    "single_latitude",
    "occasional_travel",
    "frequent_switch",
    "rapid_switch",
    "equator",
    "polar",
    "star_field",
)

# Plate grid extent (degrees).
_HA_MIN, _HA_MAX = -180.0, 180.0
_DEC_MIN, _DEC_MAX = -75.0, 75.0


def _unit_vector(lat_deg, hour_angle_deg, declination_deg):
    """Local (east, north, up) unit vector for a body.

    This is the single source of truth for the geometry: exact alt/az,
    plate nodes, and error measurement all derive from it, so they can
    never disagree about conventions.
    """
    phi = math.radians(lat_deg)
    hour = math.radians(hour_angle_deg)
    dec = math.radians(declination_deg)
    cos_dec = math.cos(dec)
    east = -cos_dec * math.sin(hour)
    north = math.sin(dec) * math.cos(phi) - cos_dec * math.cos(hour) * math.sin(phi)
    up = math.sin(dec) * math.sin(phi) + cos_dec * math.cos(hour) * math.cos(phi)
    return (east, north, up)


def _normalize_az(az_deg):
    """Azimuth into [0, 360); guards the float case (-1e-16) % 360 == 360.0."""
    az = az_deg % 360.0
    return 0.0 if az >= 360.0 else az


def _alt_az_from_vector(east, north, up):
    """Convert a (not necessarily unit) east/north/up vector to alt/az."""
    norm = math.sqrt(east * east + north * north + up * up)
    if norm == 0.0:
        raise ValueError("zero vector has no altitude/azimuth")
    alt = math.degrees(math.asin(max(-1.0, min(1.0, up / norm))))
    az = _normalize_az(math.degrees(math.atan2(east, north)))
    return (alt, az)


def exact_alt_az(lat_deg, hour_angle_deg, declination_deg):
    """Exact altitude/azimuth (degrees) of a body.

    Azimuth is from north, eastward, in [0, 360); altitude in [-90, 90].
    Hour angle is zero on the meridian and positive westward.
    """
    return _alt_az_from_vector(
        *_unit_vector(lat_deg, hour_angle_deg, declination_deg)
    )


def stereographic_project(alt_deg, az_deg):
    """Project altitude/azimuth to the plate plane; see module docstring.

    ``r = tan((90 - alt) / 2)`` (angles converted to radians for the
    tangent), ``x = r * sin(az)``, ``y = r * cos(az)``.  Zenith -> (0, 0),
    horizon -> r = 1, nadir -> infinity (``math.tan`` of pi/2, a huge
    finite float, rather than a special case).
    """
    r = math.tan(math.radians(90.0 - alt_deg) / 2.0)
    az = math.radians(az_deg)
    return (r * math.sin(az), r * math.cos(az))


def stereographic_inverse(x, y):
    """Inverse of :func:`stereographic_project`; exact up to rounding.

    Azimuth at the origin (the zenith) is reported as 0.0 by convention.
    """
    r = math.hypot(x, y)
    alt = 90.0 - 2.0 * math.degrees(math.atan(r))
    az = _normalize_az(math.degrees(math.atan2(x, y)))
    return (alt, az)


def _axis(lo, hi, step_deg):
    """Grid node coordinates from ``lo`` to ``hi`` inclusive.

    When ``step_deg`` divides the range (5 and 2.5 degrees do), nodes sit
    exactly on multiples of the step.  Otherwise the interval count is
    rounded up and the spacing shrinks slightly below ``step_deg``, so the
    endpoints are always exact nodes.
    """
    span = hi - lo
    intervals = max(1, math.ceil(span / step_deg - 1e-9))
    return [lo + span * i / intervals for i in range(intervals + 1)]


class Plate:
    """A precomputed latitude plate (tympan).

    Precomputes a grid over hour angle [-180, 180] x declination
    [-75, 75] at ``step_deg`` spacing, storing the (east, north, up)
    unit-vector components at each node.  Interpolating vector components
    (then renormalising) is smooth everywhere and has no azimuth-wrap
    problem, unlike interpolating altitude/azimuth directly.

    ``lookup`` wraps hour angle into [-180, 180] and clamps declination
    to [-75, 75] (a body outside the plate's declination range reads as
    the nearest edge row -- an honest saturation error, exercised by the
    ``star_field`` scenario).

    Attributes: ``lat_deg``, ``step_deg``, ``node_count``, ``build_cost``
    (ticks, ``node_count / 100``).
    """

    def __init__(self, lat_deg, step_deg=5.0):
        if not -90.0 <= lat_deg <= 90.0:
            raise ValueError(f"latitude out of range: {lat_deg!r}")
        if step_deg <= 0:
            raise ValueError(f"step_deg must be positive: {step_deg!r}")
        self.lat_deg = float(lat_deg)
        self.step_deg = float(step_deg)
        self._ha_nodes = _axis(_HA_MIN, _HA_MAX, self.step_deg)
        self._dec_nodes = _axis(_DEC_MIN, _DEC_MAX, self.step_deg)
        # _grid[dec_index][ha_index] -> (east, north, up).  Same formulae
        # as _unit_vector, with trig precomputed per row/column.
        phi = math.radians(self.lat_deg)
        sin_phi, cos_phi = math.sin(phi), math.cos(phi)
        ha_trig = [
            (math.sin(math.radians(ha)), math.cos(math.radians(ha)))
            for ha in self._ha_nodes
        ]
        self._grid = []
        for dec in self._dec_nodes:
            dec_r = math.radians(dec)
            sin_dec, cos_dec = math.sin(dec_r), math.cos(dec_r)
            self._grid.append(
                [
                    (
                        -cos_dec * sin_ha,
                        sin_dec * cos_phi - cos_dec * cos_ha * sin_phi,
                        sin_dec * sin_phi + cos_dec * cos_ha * cos_phi,
                    )
                    for sin_ha, cos_ha in ha_trig
                ]
            )
        self.node_count = len(self._ha_nodes) * len(self._dec_nodes)
        self.build_cost = self.node_count * BUILD_TICKS_PER_NODE

    @staticmethod
    def _bracket(nodes, value):
        """(lower_index, fraction) locating ``value`` within ``nodes``."""
        if value <= nodes[0]:
            return 0, 0.0
        if value >= nodes[-1]:
            return len(nodes) - 2, 1.0
        spacing = nodes[1] - nodes[0]
        pos = (value - nodes[0]) / spacing
        index = min(int(pos), len(nodes) - 2)
        return index, pos - index

    def lookup(self, hour_angle_deg, declination_deg):
        """Bilinear-interpolated (alt_deg, az_deg) from the plate grid.

        Exact (to floating-point rounding) at grid nodes.
        """
        ha = (hour_angle_deg + 180.0) % 360.0 - 180.0
        dec = max(_DEC_MIN, min(_DEC_MAX, declination_deg))
        ha_i, ha_frac = self._bracket(self._ha_nodes, ha)
        dec_i, dec_frac = self._bracket(self._dec_nodes, dec)
        corners = (
            (self._grid[dec_i][ha_i], (1.0 - ha_frac) * (1.0 - dec_frac)),
            (self._grid[dec_i][ha_i + 1], ha_frac * (1.0 - dec_frac)),
            (self._grid[dec_i + 1][ha_i], (1.0 - ha_frac) * dec_frac),
            (self._grid[dec_i + 1][ha_i + 1], ha_frac * dec_frac),
        )
        east = sum(vec[0] * w for vec, w in corners)
        north = sum(vec[1] * w for vec, w in corners)
        up = sum(vec[2] * w for vec, w in corners)
        return _alt_az_from_vector(east, north, up)


# --- Simulation -----------------------------------------------------------
#
# Each scenario defines a seeded trace of (true_latitude, hour_angle,
# declination) queries.  The trace depends only on (scenario, seed,
# queries) -- never on the policy -- so policies are compared on identical
# work.  Latitude contexts repeat exact values, which is what makes plate
# caching/reuse (and lazy wrong-plate readings) well-defined.

_TRAVEL_LATITUDES = (40.0, 51.5, 35.0, -33.9)
_SWITCH_LATITUDES = (40.0, 51.5, 35.0, -33.9, 64.0)
_RAPID_LATITUDES = (40.0, 51.5)


def _trace(scenario, seed, queries):
    """Deterministic query trace: list of (lat_deg, hour_angle, dec)."""
    # Integer seed mixing (not hash(), which is salted per process).
    rng = random.Random(seed * 1_000_003 + SCENARIOS.index(scenario) * 97_409)
    trace = []
    for i in range(queries):
        if scenario == "single_latitude":
            lat, dec_lo, dec_hi = 40.0, -60.0, 60.0
        elif scenario == "occasional_travel":
            # A new latitude context every 150 queries.
            lat = _TRAVEL_LATITUDES[(i // 150) % len(_TRAVEL_LATITUDES)]
            dec_lo, dec_hi = -60.0, 60.0
        elif scenario == "frequent_switch":
            # A new latitude context every 20 queries.
            lat = _SWITCH_LATITUDES[(i // 20) % len(_SWITCH_LATITUDES)]
            dec_lo, dec_hi = -60.0, 60.0
        elif scenario == "rapid_switch":
            # Latitude context alternates on every single query.
            lat = _RAPID_LATITUDES[i % len(_RAPID_LATITUDES)]
            dec_lo, dec_hi = -60.0, 60.0
        elif scenario == "equator":
            lat, dec_lo, dec_hi = 0.0, -60.0, 60.0
        elif scenario == "polar":
            lat, dec_lo, dec_hi = 85.0, -30.0, 75.0
        elif scenario == "star_field":
            # Declinations wider than the plate grid [-75, 75]: readings
            # beyond the edge saturate, by design.
            lat, dec_lo, dec_hi = 40.0, -80.0, 80.0
        else:  # pragma: no cover - guarded by run_simulation validation
            raise ValueError(f"unknown scenario: {scenario!r}")
        hour_angle = rng.uniform(-180.0, 180.0)
        declination = rng.uniform(dec_lo, dec_hi)
        trace.append((lat, hour_angle, declination))
    return trace


def _circular_diff_deg(a, b):
    """Smallest absolute angular difference between two azimuths."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _separation_deg(alt1, az1, alt2, az2):
    """Great-circle separation between two alt/az directions."""
    def vec(alt, az):
        alt_r, az_r = math.radians(alt), math.radians(az)
        return (
            math.cos(alt_r) * math.sin(az_r),
            math.cos(alt_r) * math.cos(az_r),
            math.sin(alt_r),
        )

    v1, v2 = vec(alt1, az1), vec(alt2, az2)
    dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(v1, v2))))
    return math.degrees(math.acos(dot))


def run_simulation(policy, scenario, seed=42, queries=600):
    """Run one policy over one scenario; return a metrics dict.

    Policies: ``digital`` (exact trig per query), ``astrolabe`` (5-degree
    plate, swap on latitude-context change), ``astrolabe_fine``
    (2.5-degree plate, higher build/swap cost), ``astrolabe_lazy`` (swap
    only when the true latitude has moved >= 15 degrees from the installed
    plate; otherwise read the wrong plate and pay in accuracy).

    Errors are measured against the exact answer at the *true* latitude.
    ``mean_az_error_deg`` uses circular differences and only counts
    queries whose exact altitude is above 5 degrees, where azimuth is
    well-conditioned (near the zenith azimuth swings wildly for tiny
    position changes, which would be singularity noise, not plate error).
    ``within_half_degree`` is the rate of queries whose great-circle
    separation from exact is <= 0.5 degrees.

    All metric values are JSON-serialisable floats/ints/strings.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy: {policy!r} (expected one of {POLICIES})")
    if scenario not in SCENARIOS:
        raise ValueError(
            f"unknown scenario: {scenario!r} (expected one of {SCENARIOS})"
        )
    if queries <= 0:
        raise ValueError(f"queries must be positive: {queries!r}")

    trace = _trace(scenario, seed, queries)

    step_deg = FINE_STEP_DEG if policy == "astrolabe_fine" else COARSE_STEP_DEG
    swap_ticks = (
        FINE_PLATE_SWAP_TICKS if policy == "astrolabe_fine" else PLATE_SWAP_TICKS
    )

    plates = {}  # true latitude -> Plate, built lazily, cached for reuse
    installed = None  # currently installed Plate (None for digital)
    swaps = 0
    total_cost = 0.0

    alt_error_sum = 0.0
    max_alt_error = 0.0
    az_error_sum = 0.0
    az_error_count = 0
    within_half = 0

    for true_lat, hour_angle, declination in trace:
        exact_alt, exact_az = exact_alt_az(true_lat, hour_angle, declination)

        if policy == "digital":
            alt, az = exact_alt, exact_az
            total_cost += DIGITAL_QUERY_TICKS
        else:
            if installed is None:
                need_swap = False  # first installation is not a swap
                install_lat = true_lat
            elif policy == "astrolabe_lazy":
                need_swap = (
                    abs(true_lat - installed.lat_deg) >= LAZY_SWAP_THRESHOLD_DEG
                )
                install_lat = true_lat
            else:
                need_swap = installed.lat_deg != true_lat
                install_lat = true_lat

            if installed is None or need_swap:
                if install_lat not in plates:
                    plates[install_lat] = Plate(install_lat, step_deg=step_deg)
                    total_cost += plates[install_lat].build_cost
                if installed is not None:
                    swaps += 1
                    total_cost += swap_ticks
                installed = plates[install_lat]

            alt, az = installed.lookup(hour_angle, declination)
            total_cost += PLATE_LOOKUP_TICKS

        alt_error = abs(alt - exact_alt)
        alt_error_sum += alt_error
        max_alt_error = max(max_alt_error, alt_error)
        if exact_alt > 5.0:
            az_error_sum += _circular_diff_deg(az, exact_az)
            az_error_count += 1
        if _separation_deg(alt, az, exact_alt, exact_az) <= 0.5:
            within_half += 1

    return {
        "policy": policy,
        "scenario": scenario,
        "queries": queries,
        "mean_alt_error_deg": alt_error_sum / queries,
        "max_alt_error_deg": max_alt_error,
        "mean_az_error_deg": (az_error_sum / az_error_count) if az_error_count else 0.0,
        "within_half_degree": within_half / queries,
        "mean_latency_ticks": total_cost / queries,
        "total_cost_ticks": total_cost,
        "swaps": swaps,
        "plate_builds": len(plates),
    }


def run_benchmark(seeds=(42, 43, 44, 45, 46)):
    """All policies x all scenarios, averaged over ``seeds``.  Deterministic.

    Returns a JSON-serialisable dict::

        {"seeds": [...], "queries": 600,
         "policies": [...], "scenarios": [...],
         "results": {scenario: {policy: {metric: mean, ...}}}}

    Numeric metrics are means across seeds (so ``swaps`` and
    ``plate_builds`` are floats here, unlike in ``run_simulation``).
    """
    seeds = tuple(seeds)
    if not seeds:
        raise ValueError("seeds must be non-empty")
    numeric_keys = (
        "mean_alt_error_deg",
        "max_alt_error_deg",
        "mean_az_error_deg",
        "within_half_degree",
        "mean_latency_ticks",
        "total_cost_ticks",
        "swaps",
        "plate_builds",
    )
    results = {}
    for scenario in SCENARIOS:
        results[scenario] = {}
        for policy in POLICIES:
            runs = [run_simulation(policy, scenario, seed=seed) for seed in seeds]
            results[scenario][policy] = {
                key: sum(run[key] for run in runs) / len(runs)
                for key in numeric_keys
            }
    return {
        "seeds": list(seeds),
        "queries": 600,
        "policies": list(POLICIES),
        "scenarios": list(SCENARIOS),
        "results": results,
    }
