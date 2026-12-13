# Astrolabe Protocol

**Analog computation plates** — a rotating rete over latitude plates
(tympans), stereographic projection, precomputed tables traded against
live digital computation, and plate swapping when the context (latitude)
changes. A research toy / simulation: what does precomputation buy, and
what does a context switch cost?

**Live demo:** https://geltraxgt.github.io/astrolabe-protocol/
**Spec:** [SPEC.md](SPEC.md) (RFC-style, explicitly not IETF)

![Demo](docs/screenshots/demo.png)
![Rete rotating, plates swapping](docs/screenshots/rete.gif)

## The idea

An astrolabe is a precomputed computer. The plate encodes one latitude's
sky geometry; the rete rotates over it with the hour angle; reading a
body's altitude/azimuth is a lookup, not a calculation. Travel to a new
latitude and you must swap the plate — the context switch. This protocol
models that trade exactly:

- `digital` — exact spherical trig per query, 10 ticks, zero error.
- `astrolabe` — 5° plate grid lookup (bilinear over unit vectors),
  1 tick, swap plate on latitude change (40 ticks), build charged once
  per latitude (nodes/100).
- `astrolabe_fine` — 2.5° plate, ~4× the nodes, 90-tick swaps.
- `astrolabe_lazy` — only swap if latitude moved ≥15°; otherwise read
  the wrong plate and pay in accuracy.

Stereographic projection `r = tan((90 − alt)/2)`, azimuth as polar
angle: zenith r=0, horizon r=1. Errors measured against exact trig at
the *true* latitude. Identical seeded traces across policies.

## Benchmark (real run, `bench/results.json`, 5 seeds × 600 queries)

Mean altitude error° / mean latency ticks:

| scenario | digital | astrolabe | fine | lazy |
|---|---:|---:|---:|---:|
| single latitude | 0 / 10.00 | 0.008 / **1.04** | 0.002 / 1.15 | 0.008 / 1.04 |
| occasional travel | 0 / 10.00 | 0.008 / **1.35** | 0.002 / 2.04 | 2.468 / 1.14 |
| frequent switch | 0 / 10.00 | 0.009 / **3.12** | 0.002 / 6.09 | 2.000 / 2.25 |
| rapid switch | 0 / **10.00** | 0.009 / 41.01 | 0.002 / 91.14 | 3.466 / 1.04 |
| equator | 0 / 10.00 | 0.007 / **1.04** | 0.002 / 1.15 | 0.007 / 1.04 |
| polar | 0 / 10.00 | 0.011 / **1.04** | 0.003 / 1.15 | 0.011 / 1.04 |
| star field | 0 / 10.00 | 0.127 / **1.04** | 0.122 / 1.15 | 0.127 / 1.04 |

## Honest reading

- **In one context, the plate is ~10× cheaper at 0.008° mean error** —
  precomputation amortises beautifully when nothing changes. That is
  the whole historical point of the instrument.
- **Rapid context switching destroys it.** Alternating latitude every
  query: 599 swaps, 41 ticks/query vs digital's 10 — the analog
  computer spends its life swapping plates. Fine plates are worse
  (91 ticks): precision you must re-install is precision you pay for
  at every switch.
- **Lazy swapping trades accuracy for survival**: 1.04 ticks under rapid
  switching, but mean error 3.47°, only 50% of readings within half a
  degree. The wrong plate is not an approximation, it is a different sky.
- **Star field exposes the plate edge**: declinations beyond the grid's
  ±75° clamp saturate — max error 4.58°, and the fine plate does not
  fix it (0.122 vs 0.127 mean). Range limits are not resolution limits.
- Digital wins accuracy everywhere, by definition. The tick constants
  are invented; the shape — amortisation vs switch cost vs wrong-context
  error — is the result, and it is the same shape as caches, JIT
  specialisation, and per-tenant precomputation today.

## Run it

```sh
./bin/astrolabe demo
./bin/astrolabe sim astrolabe rapid_switch
./bin/astrolabe bench        # writes bench/results.json
python3 -m unittest discover -s tests
```

## Honest limits

Simulation only: invented tick costs, no real brass, friction, reading
parallax, or manufacturing error; plate grid is a digital table wearing
analog clothes (a real rete is continuous, so interpolation error here
is a model of engraving/reading resolution, not physics); azimuth
singularity near zenith handled by exclusion in metrics; demo mirrors
rules in miniature, bench numbers authoritative.

## Future work

Continuous-rete error model (reading resolution instead of grid step),
plate caching with limited plate slots (LRU tympans), shared plates
across near latitudes with correction terms, second implementation
against SPEC.

MIT. Crazy Concepts series — spec, working implementation, honest
benchmark, losses included.
