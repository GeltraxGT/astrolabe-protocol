#!/usr/bin/env python3
"""Benchmark runner for the Astrolabe Protocol (Slice B).

Writes ``bench/results.json`` from ``astrolabe.core.run_benchmark``.

Refusal contract: if the core (Slice A) is absent, this script refuses
with exit code 2 and writes nothing. It never fabricates results.
Exit codes: 0 = results written, 2 = core absent (refusal),
1 = runtime failure (core present but benchmark failed or returned a
malformed result).
"""

import importlib
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_PATH = os.path.join(REPO_ROOT, "bench", "results.json")


def load_core():
    """Import astrolabe.core, ensuring the repo root is importable.

    Raises ModuleNotFoundError if the core package is absent.
    """
    if REPO_ROOT not in sys.path:
        sys.path.insert(0, REPO_ROOT)
    return importlib.import_module("astrolabe.core")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        print("usage: bench.py  (no arguments)", file=sys.stderr)
        return 2
    try:
        core = load_core()
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.split(".")[0] == "astrolabe":
            print(
                "error: astrolabe.core is absent; refusing to fabricate "
                "benchmark results (no results.json written)",
                file=sys.stderr,
            )
            return 2
        print(f"error: core import failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # core present but broken
        print(f"error: core import failed: {exc}", file=sys.stderr)
        return 1

    run_benchmark = getattr(core, "run_benchmark", None)
    if not callable(run_benchmark):
        print(
            "error: astrolabe.core has no run_benchmark; refusing to "
            "fabricate benchmark results (no results.json written)",
            file=sys.stderr,
        )
        return 2

    try:
        results = run_benchmark()
    except Exception as exc:
        print(f"error: run_benchmark failed: {exc}", file=sys.stderr)
        return 1

    if not isinstance(results, dict) or not results:
        print(
            "error: run_benchmark returned a malformed result "
            f"({type(results).__name__}); nothing written",
            file=sys.stderr,
        )
        return 1

    try:
        payload = json.dumps(results, indent=2, sort_keys=True) + "\n"
    except (TypeError, ValueError) as exc:
        print(f"error: benchmark result is not JSON-serialisable: {exc}",
              file=sys.stderr)
        return 1

    # Write atomically: a partial results.json must never look complete.
    tmp_path = RESULTS_PATH + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_path, RESULTS_PATH)
    except OSError as exc:
        print(f"error: could not write {RESULTS_PATH}: {exc}",
              file=sys.stderr)
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        return 1

    print(f"wrote {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
