# Astrolabe Protocol — binding contract

Research toy / simulation. Analog computation plates: a rotating rete over
latitude plates (tympans), stereographic projection, precomputed tables
traded against live digital computation, plate swapping when the context
(latitude) changes.

## Core API (Slice A, `astrolabe/core.py`, stdlib only)

- `exact_alt_az(lat_deg, hour_angle_deg, declination_deg) -> (alt_deg, az_deg)`
  Spherical astronomy: altitude/azimuth of a body. Azimuth from north,
  eastward, in [0, 360). Altitude in [-90, 90].
- `stereographic_project(alt_deg, az_deg) -> (x, y)` and
  `stereographic_inverse(x, y) -> (alt_deg, az_deg)`
  Projection from the south celestial pole onto the equatorial plane:
  r = tan((90 - alt) / 2) in radians terms; zenith maps to r = tan(0)=0
  only if defined so — document the exact convention chosen and test the
  round-trip. (Choose one convention, state it in SPEC, keep inverse exact.)
- `class Plate`: `Plate(lat_deg, step_deg=5.0)` precomputes a grid over
  hour angle [-180, 180] x declination [-75, 75] storing unit-vector
  components (smooth interpolation, no azimuth wrap problem).
  `.lookup(hour_angle_deg, declination_deg) -> (alt_deg, az_deg)` bilinear.
  Attributes: `lat_deg`, `step_deg`, `node_count`, `build_cost` (ticks).
- `run_simulation(policy, scenario, seed=42, queries=600) -> dict`
  Policies: `digital` (exact trig per query), `astrolabe` (plate lookup,
  swap plate on latitude-context change, swap cost charged),
  `astrolabe_fine` (2.5 deg plate, higher build/swap cost),
  `astrolabe_lazy` (only swap if latitude moved >= 15 deg from plate;
  otherwise read the wrong plate and pay in accuracy).
  Scenarios: `single_latitude`, `occasional_travel`, `frequent_switch`,
  `rapid_switch`, `equator`, `polar`, `star_field` (wide declinations).
  Identical seeded query trace across policies per (scenario, seed).
  Metrics (JSON-serialisable floats/ints): `policy`, `scenario`, `queries`,
  `mean_alt_error_deg`, `max_alt_error_deg`, `mean_az_error_deg`
  (circular difference, only where exact altitude > 5 deg to avoid
  azimuth singularity noise — document), `within_half_degree` (rate),
  `mean_latency_ticks`, `total_cost_ticks`, `swaps`, `plate_builds`.
  Cost model (documented constants): digital query 10 ticks; plate lookup
  1 tick; plate swap 40 ticks (fine 90); plate build charged once per
  distinct latitude plate created, proportional to node_count / 100.
  Conservation: queries counted once; errors measured vs exact at the
  *true* latitude.
- `run_benchmark(seeds=(42,43,44,45,46)) -> dict` all policies x scenarios,
  means. Deterministic.

## Slice B: SPEC.md, bench, CLI
- `SPEC.md` RFC-style, explicitly not IETF: rete/plate model, stereographic
  projection convention, table resolution vs accuracy, plate-swap protocol,
  context = latitude, measurement rules, abuse (wrong-plate readings,
  stale plates, precision lying), honest limits (digital wins accuracy;
  analog win is latency/energy model only; constants invented).
- `bench/bench.py` writes `bench/results.json` from `run_benchmark`;
  refuses (exit 2) rather than fabricates if core absent.
- `bin/astrolabe` executable: `demo|bench|sim`, exit 0/2/1.
  `sim <policy> <scenario>` prints metrics. No committed results.json
  from Slice B (integration generates it); a test may check shape only
  if the file exists.

## Slice C: demo (`web/`)
- `web/index.html` + JS/CSS, zero external resources. Canvas astrolabe:
  plate with almucantar-like circles, rotating rete with star pointers,
  latitude plate selector (swap animation), policy toggle
  (digital vs astrolabe vs lazy), counters in words (error, latency,
  swaps), labelled in-browser simulation, keyboard + reduced-motion,
  loading state. JS mirrors rules in miniature; bench numbers authoritative.

## Rules
- Python stdlib only; unittest; CI 3.10 + 3.12.
- No backdating, no credentials, GeltraxGT only.
- Honest losses in README (integration): digital exact; plate error grows
  with step and near poles; swaps erase latency win under rapid switching;
  build cost amortises only with reuse.
