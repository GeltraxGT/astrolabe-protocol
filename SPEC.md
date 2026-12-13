# Astrolabe Protocol Specification

```
Astrolabe Protocol                              Research Toy / Simulation
Category: Informational (project-local)         Slice B

                    Analog Computation Plates:
          Rete, Latitude Plates, and Plate-Swap Protocol
```

## Status of This Memo

This document is written in the style of an RFC for readability. It is
**not an IETF RFC**, was not produced by the IETF, has no RFC number, and
claims no IETF consensus, review, or endorsement. It specifies only the
behaviour of this repository's research toy / simulation, as bound by
`CONTRACT.md`. Where this document and `CONTRACT.md` disagree,
`CONTRACT.md` wins and this document is a bug.

The key words "MUST", "MUST NOT", "SHOULD", and "MAY" in this document are
to be interpreted as describing conformance of implementations of this
toy, in the usual RFC 2119 sense, and nothing more.

## Abstract

An astrolabe computes by geometry instead of arithmetic: a rotating rete
(a pierced star map) turns over a fixed plate (tympan) engraved for one
latitude, and positions are read off where the rete's pointers fall on
the plate's coordinate curves. The Astrolabe Protocol models that trade
in software. Exact spherical astronomy ("digital") is compared against
precomputed latitude plates ("analog"): a plate pays an up-front build
cost and a swap cost whenever the latitude context changes, and in
return answers each query by table lookup instead of trigonometry. A
lazy variant avoids swaps by reading a plate engraved for the wrong
latitude, paying in accuracy instead of latency. This document defines
the rete/plate model, the stereographic projection convention, table
resolution versus accuracy, the plate-swap protocol, the measurement
rules, known abuse cases, and the honest limits of the model.

## 1. Introduction

The question this toy asks is narrow: if computation can be precomputed
into a physical (here, tabular) artefact specialised for one context,
when does reusing that artefact beat recomputing exactly, and what does
changing context cost? Latitude is the context. A plate is correct for
exactly one latitude; travel invalidates it.

This is a simulation with invented cost constants (Section 8). It is
not a claim about real astrolabes' historical accuracy, real hardware
energy, or any production system. Digital computation wins on accuracy
by construction; the only contest is the modelled latency/cost, and
even that contest is lost by the plate under rapid context switching.

## 2. Terminology

- **Body**: a celestial object identified by declination and hour angle.
- **Declination** (`declination_deg`): angular distance north (+) or
  south (-) of the celestial equator, in degrees.
- **Hour angle** (`hour_angle_deg`): angular distance west of the local
  meridian, in degrees; negative before meridian crossing (morning),
  positive after (afternoon).
- **Altitude** (`alt_deg`): angular height above the horizon, in
  [-90, 90] degrees.
- **Azimuth** (`az_deg`): direction measured from north, eastward, in
  [0, 360) degrees. North is 0, east is 90, south is 180, west is 270.
- **Context**: the observer's latitude (`lat_deg`). This is the only
  context variable in the protocol.
- **Plate** (tympan): a precomputed table for one latitude. A plate is
  a cache specialised to one context value.
- **Rete**: the rotating component that carries the body's position
  (hour angle / declination) over the plate. In this model the rete is
  the query itself: presenting a query is rotating the rete to that
  body's position and reading the plate beneath it.
- **Swap**: replacing the installed plate with a plate for a different
  latitude. Swaps cost ticks (Section 8).
- **Stale plate**: an installed plate whose latitude no longer matches
  the true context latitude.
- **Wrong-plate reading**: an answer read from a stale plate. It is a
  well-formed answer to a different question than the one asked.
- **Tick**: the abstract cost unit. Ticks are invented constants, not
  measured time or energy (Section 12).

## 3. The Rete/Plate Model

The model has three parts, mirroring the instrument:

1. The **plate** encodes everything that depends only on latitude: for
   a grid of (hour angle, declination) positions it stores the
   resulting direction of the body as seen from that latitude.
2. The **rete** encodes everything that depends only on the body and
   the time: its hour angle and declination. Rotating the rete is
   choosing a query point.
3. **Reading** the instrument is interpolating the plate at the rete's
   position to obtain altitude and azimuth.

Consequences that the protocol takes seriously:

- A plate is useless at the wrong latitude in exactly the way a cache
  keyed by latitude is useless for a different key: it still returns
  values, and they are still smooth and plausible, but they answer for
  the plate's latitude, not the observer's.
- The rete is latitude-independent. The same query trace can therefore
  be replayed against every policy, and MUST be, so that policies are
  compared on identical work (Section 9).
- Precomputation is not free and is not amortised by magic: building a
  plate costs in proportion to its size, and that cost is charged to
  the policy that builds it.

## 4. Exact Computation (the Digital Baseline)

`exact_alt_az(lat_deg, hour_angle_deg, declination_deg)` returns
`(alt_deg, az_deg)` by spherical astronomy, with azimuth from north,
eastward, in [0, 360), and altitude in [-90, 90]. The standard
relations are:

```
sin(alt) = sin(dec) * sin(lat) + cos(dec) * cos(lat) * cos(HA)
az       = atan2(sin(HA), cos(HA) * sin(lat) - tan(dec) * cos(lat))
           + 180 degrees, reduced modulo 360
```

The digital policy evaluates this per query. It is exact up to
floating-point rounding, has no context, never swaps, and is the
reference against which every plate reading is scored. Errors are
always measured against exact computation at the **true** latitude,
never at the installed plate's latitude; scoring a wrong-plate reading
against the plate's own latitude would define the error away.

## 5. Stereographic Projection Convention

The plate's geometry is the classical stereographic projection. This
project fixes exactly one convention, and implementations MUST use it
so that projection and inverse are exact inverses of each other:

```
r     = tan((90 - alt) / 2)          [angle converted to radians]
theta = az                            [azimuth angle, from north, eastward]
x     = r * sin(theta)
y     = r * cos(theta)
```

That is: `r = tan((90 - alt) / 2)` with the half-angle taken in
radians, and the azimuth is the polar angle of the projected point,
measured from north (+y axis) eastward toward east (+x axis). The
inverse is:

```
r   = hypot(x, y)
alt = 90 - 2 * atan(r)                [converted back to degrees]
az  = atan2(x, y), reduced modulo 360 degrees into [0, 360)
```

Properties of this convention, all of which tests SHOULD pin down:

- Zenith (alt = 90) maps to `r = tan(0) = 0`, the centre of the plate.
- The horizon (alt = 0) maps to `r = tan(45 degrees) = 1`, the unit
  circle. Almucantars (circles of constant altitude) are concentric
  circles of radius `r`.
- Below-horizon altitudes map to `r > 1`, outside the horizon circle;
  the nadir (alt = -90) is at infinity and has no finite projection.
- Azimuth is undefined at the zenith (r = 0): every azimuth projects
  to the same central point, and the inverse returns azimuth 0 there
  by the `atan2(0, 0)` convention. This singularity is real geometry,
  not an implementation bug, and it motivates the azimuth measurement
  rule in Section 9.
- Round-trip: `stereographic_inverse(stereographic_project(alt, az))`
  MUST reproduce `(alt, az)` to floating-point precision for all
  alt in (-90, 90] and az in [0, 360), except azimuth at the zenith.

## 6. Plates: Resolution versus Accuracy

A plate `Plate(lat_deg, step_deg=5.0)` precomputes a grid over hour
angle [-180, 180] degrees by declination [-75, 75] degrees, storing
unit-vector components of the body's direction at each grid node.
Storing vector components (rather than altitude/azimuth pairs) keeps
interpolation smooth and avoids the azimuth wrap discontinuity at
0/360 degrees. `lookup(hour_angle_deg, declination_deg)` bilinearly
interpolates the stored components and converts back to
`(alt_deg, az_deg)`. A plate exposes `lat_deg`, `step_deg`,
`node_count`, and `build_cost` (ticks).

Resolution arithmetic for the two plate grades in this protocol:

| Grade | Step | HA nodes | Dec nodes | node_count | Build cost |
|-------|------|----------|-----------|------------|------------|
| standard | 5.0 deg | 73 | 31 | 2,263 | 22.63 ticks |
| fine (`astrolabe_fine`) | 2.5 deg | 145 | 61 | 8,845 | 88.45 ticks |

(Build cost is `node_count / 100` ticks, Section 8.)

The trade-off, stated plainly:

- Finer steps interpolate more accurately — bilinear error on a smooth
  field shrinks roughly with the square of the step — but node count,
  build cost, and swap cost all grow. Halving the step roughly
  quadruples the table.
- Error is not uniform. It grows where the direction field curves
  fastest, notably near the poles and near the zenith azimuth
  singularity, and a coarse plate there can be wrong by far more than
  its average error suggests. Mean error alone MUST NOT be quoted
  without max error alongside it (Section 9).
- The plate domain is declination [-75, 75]. Queries outside the
  engraved domain have no honest plate reading; an implementation
  MUST NOT silently present an extrapolated or clamped value as if it
  were an in-domain reading of equal standing. (The `star_field`
  scenario deliberately stresses wide declinations.)
- A plate never beats exact computation on accuracy. At best it
  approaches it as step shrinks, while its build/swap costs grow
  toward, and then past, the cost of just computing digitally.

## 7. Policies and the Plate-Swap Protocol

### 7.1 Policies

- `digital`: exact trigonometry per query. No plate, no swaps, no
  context. Cost 10 ticks per query.
- `astrolabe`: standard 5-degree plate. On a latitude-context change,
  swap to a plate for the new latitude (building it first if this
  latitude has never been seen), charging the swap cost.
- `astrolabe_fine`: as `astrolabe`, but with 2.5-degree plates and
  the higher fine swap cost. Buys accuracy with build/swap cost.
- `astrolabe_lazy`: standard plate, but only swap when the true
  latitude has moved at least 15 degrees from the installed plate's
  latitude. Otherwise keep reading the installed (wrong) plate and
  pay in accuracy. This is the "close enough" heuristic, and the
  benchmark exists partly to price it honestly.

### 7.2 Swap protocol

The installed-plate state machine is deliberately small:

```
            context change, policy swaps
  [no plate] ----------------------------> [plate for latitude L]
       ^                                        |   ^
       |              context change to L' != L |   | swap/build for L'
       +----------------------------------------+---+
            (lazy policy: remain installed while |lat - L| < 15 deg,
             reading the stale plate; swap once |lat - L| >= 15 deg)
```

Rules:

1. A plate MUST be built at most once per distinct latitude per run;
   revisiting a latitude reuses the existing plate. Build cost is
   charged once per distinct latitude plate created.
2. Every installation of a different plate than the one currently
   installed is a swap and MUST be charged the swap cost, including
   the first installation after start. Reinstalling the already
   installed plate is not a swap.
3. The lazy policy's 15-degree threshold is measured from the
   **installed plate's** latitude, not from the latitude at the last
   query, so slow drift accumulates until it forces a swap rather
   than creeping indefinitely in sub-threshold steps.
4. A query MUST be answered exactly once, by exactly one method
   (exact, or the currently installed plate), and charged exactly
   once. Conservation of queries is a measurement invariant
   (Section 9), not an implementation detail.
5. Swapping MUST NOT retroactively change earlier answers. The trace
   is a history, not a batch that can be re-read with a better plate.

### 7.3 Scenarios

Scenarios define how the latitude context and the query trace evolve:
`single_latitude` (context never changes; the plate's best case),
`occasional_travel` (rare context changes), `frequent_switch` and
`rapid_switch` (context changes often / constantly; the plate's worst
case, where swap costs erase the lookup saving), `equator` and `polar`
(extreme latitudes, where geometry is least forgiving), and
`star_field` (wide declinations, stressing the plate domain edges).

## 8. Cost Model

All constants are invented for the simulation and MUST be quoted as
such. They model a latency/energy intuition — lookup cheaper than
computation, context switch expensive, precomputation proportional to
table size — and nothing empirical.

| Operation | Cost |
|-----------|------|
| Digital exact query | 10 ticks |
| Plate lookup | 1 tick |
| Plate swap (standard / lazy) | 40 ticks |
| Plate swap (fine) | 90 ticks |
| Plate build | `node_count / 100` ticks, once per distinct latitude |

Total cost is the sum over the run; mean latency is total cost divided
by query count, so build and swap costs are amortised into the mean
rather than hidden beside it. A policy that looks cheap per query but
swaps constantly MUST show that in `mean_latency_ticks`, not only in
a separate counter — although `swaps` and `plate_builds` are also
reported raw so the composition of the cost can be audited.

## 9. Measurement Rules

`run_simulation(policy, scenario, seed=42, queries=600)` returns a
JSON-serialisable metrics dict; `run_benchmark(seeds=(42, 43, 44, 45,
46))` runs all policies across all scenarios and reports means. Both
are deterministic for a given seed.

- **Identical traces.** For a given (scenario, seed), every policy
  MUST be run over the identical seeded query trace — same latitudes,
  hour angles, and declinations, in the same order. Comparing policies
  on different traces measures the trace, not the policy.
- **Reference.** Errors are measured against exact computation at the
  true latitude (Section 4).
- **Altitude error.** `mean_alt_error_deg` and `max_alt_error_deg` are
  the mean and maximum absolute altitude error over all queries.
- **Azimuth error.** `mean_az_error_deg` is the mean circular azimuth
  difference (the smaller way around the 0/360 wrap), counted **only
  where the exact altitude is above 5 degrees**. Near and below the
  horizon, and near the zenith singularity, azimuth swings wildly for
  tiny position changes; including those queries would let singularity
  noise dominate a metric that is supposed to describe reading
  quality. This exclusion MUST be documented wherever the number is
  quoted, because it flatters every policy equally.
- **Within half a degree.** `within_half_degree` is the rate (fraction
  of queries) whose altitude error is within 0.5 degrees. It is a
  rate, not a count, and it is about altitude only; azimuth quality
  is reported separately above.
- **Cost.** `mean_latency_ticks`, `total_cost_ticks`, `swaps`, and
  `plate_builds` follow Section 8. `policy`, `scenario`, and
  `queries` identify the run.
- **No fabricated numbers.** Tooling that cannot run the real core
  MUST refuse (exit 2) rather than emit placeholder metrics. A
  benchmark file that exists must have been produced by
  `run_benchmark`; a missing core produces no file, not a fake one.

## 10. Abuse and Failure Modes

The failure modes of this protocol are mostly ways of reading the
wrong plate while sounding precise. Implementations and reports
SHOULD treat the following as abuse, whether accidental or deliberate:

- **Wrong-plate readings.** Answering from a plate engraved for a
  different latitude and presenting the result as the answer for the
  true latitude. The lazy policy does this openly and is scored for
  it; doing it silently — e.g. caching plates by rounded latitude
  without saying so — is the same error with the accounting removed.
- **Stale plates.** Keeping an installed plate after the context has
  moved, beyond any declared lazy threshold, or reusing a plate built
  for a latitude that merely resembles the current one. Staleness is
  defined against the true context, not against the last swap.
- **Precision lying.** Quoting plate readings to more decimal places
  than the table step can support; quoting mean error without max
  error; quoting azimuth error without the altitude-above-5-degrees
  exclusion; quoting per-query lookup cost without build/swap
  amortisation. Each converts an honest loss into an apparent win.
- **Trace shopping.** Choosing seeds, scenarios, or query counts after
  seeing results, or running policies on different traces. Seeds are
  fixed by the benchmark definition precisely to remove this lever.
- **Domain smuggling.** Reading declinations outside [-75, 75] (or
  latitudes the plate was not built for) and folding the results into
  headline metrics as if they were in-domain.
- **Fabricated benchmarks.** Emitting `bench/results.json`, demo
  numbers, or CLI metrics without the core that computes them. The
  refusal behaviour (exit 2, no file written) exists to make this
  impossible by accident.

## 11. Security Considerations

This is an offline simulation; it has no network protocol, no
credentials, and no untrusted input beyond command-line arguments.
The relevant risks are integrity risks to its own numbers, covered in
Section 10: the main defence is that every number is reproducible
from a stated seed by running the benchmark, and that tooling refuses
to invent numbers it cannot compute. CLI arguments (policy, scenario,
seed, query count) MUST be validated, with unknown values rejected
rather than silently mapped to a default policy or scenario, since a
silent default would mislabel the resulting metrics.

## 12. Honest Limits

- Digital wins accuracy, always. The plate's only possible win is in
  the invented latency/cost model, and that win exists only when the
  context is stable enough to amortise build and swap costs.
- Under rapid context switching, swaps erase the latency win and the
  plate policies can cost more than digital while also being wrong.
  That outcome is a result, not a bug, and MUST be reported as one.
- The lazy policy trades a bounded number of swaps for unbounded
  (within its 15-degree band) latitude error; near the poles that
  error is not small, and its headline cost saving must be read next
  to its error metrics.
- Plate error grows with step size and near the poles/zenith; the
  fine plate buys some of that back at roughly quadruple table size.
- Build cost amortises only with reuse. A latitude visited once pays
  full build plus swap for a handful of cheap lookups and loses.
- Ticks are invented. Nothing here measures real astrolabe use, real
  CPU time, or real energy, and the constants (10 / 1 / 40 / 90 /
  node_count/100) were chosen to make the trade-off legible, not
  fitted to any hardware.
- The model omits refraction, precession, proper motion, observer
  height, and every other real-world correction. It is spherical
  astronomy at textbook level, on purpose.

## 13. IANA Considerations

None. This document requests no registries, code points, or port
numbers, consistent with it not being an IETF document.

## 14. References

- Historical astrolabe construction: rete over latitude tympans,
  stereographic projection of the celestial sphere onto the equatorial
  plane. (Background only; no historical accuracy is claimed.)
- Spherical astronomy: standard altitude/azimuth relations from hour
  angle, declination, and latitude (Section 4).
- RFC 2119: key words for use in specifications to indicate
  requirement levels. Cited for the keyword convention only; this
  document is not an IETF RFC.
- `CONTRACT.md` in this repository: the binding contract for slices,
  APIs, policies, scenarios, metrics, and cost constants.
