"""Slice B tests: SPEC, bench, CLI.

These tests MUST pass without astrolabe.core present (Slice A may not
be merged yet) and must keep passing after it lands. Refusal and
success paths are therefore exercised in a temporary copy of the
Slice B files, with either no core at all or a stub core, never
against whatever core happens to be in the real tree. No stub is
committed, and no bench/results.json is required: if one exists
(generated at integration time) only its shape is checked.
"""

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_PATH = os.path.join(REPO_ROOT, "bin", "astrolabe")
BENCH_PATH = os.path.join(REPO_ROOT, "bench", "bench.py")
SPEC_PATH = os.path.join(REPO_ROOT, "SPEC.md")
RESULTS_PATH = os.path.join(REPO_ROOT, "bench", "results.json")

METRIC_KEYS = {
    "policy", "scenario", "queries", "mean_alt_error_deg",
    "max_alt_error_deg", "mean_az_error_deg", "within_half_degree",
    "mean_latency_ticks", "total_cost_ticks", "swaps", "plate_builds",
}

STUB_CORE = '''
POLICIES = ("digital", "astrolabe", "astrolabe_fine", "astrolabe_lazy")
SCENARIOS = ("single_latitude", "occasional_travel", "frequent_switch",
             "rapid_switch", "equator", "polar", "star_field")


def run_simulation(policy, scenario, seed=42, queries=600):
    if policy not in POLICIES:
        raise ValueError("unknown policy: %r" % (policy,))
    if scenario not in SCENARIOS:
        raise ValueError("unknown scenario: %r" % (scenario,))
    return {
        "policy": policy,
        "scenario": scenario,
        "queries": queries,
        "mean_alt_error_deg": 0.0,
        "max_alt_error_deg": 0.0,
        "mean_az_error_deg": 0.0,
        "within_half_degree": 1.0,
        "mean_latency_ticks": 10.0,
        "total_cost_ticks": 10.0 * queries,
        "swaps": 0,
        "plate_builds": 0,
    }


def run_benchmark(seeds=(42, 43, 44, 45, 46)):
    return {
        policy: {scenario: run_simulation(policy, scenario)
                 for scenario in SCENARIOS}
        for policy in POLICIES
    }
'''


def make_tree(with_stub_core):
    """Copy Slice B files into a temp tree; optionally add a stub core."""
    root = tempfile.mkdtemp(prefix="astrolabe-slice-b-")
    os.makedirs(os.path.join(root, "bin"))
    os.makedirs(os.path.join(root, "bench"))
    shutil.copyfile(BIN_PATH, os.path.join(root, "bin", "astrolabe"))
    os.chmod(os.path.join(root, "bin", "astrolabe"), 0o755)
    shutil.copyfile(BENCH_PATH, os.path.join(root, "bench", "bench.py"))
    if with_stub_core:
        pkg = os.path.join(root, "astrolabe")
        os.makedirs(pkg)
        with open(os.path.join(pkg, "__init__.py"), "w") as fh:
            fh.write("")
        with open(os.path.join(pkg, "core.py"), "w") as fh:
            fh.write(STUB_CORE)
    return root


def run_cli(root, *args):
    return subprocess.run(
        [sys.executable, os.path.join(root, "bin", "astrolabe"), *args],
        capture_output=True, text=True, timeout=60,
    )


def run_bench(root):
    return subprocess.run(
        [sys.executable, os.path.join(root, "bench", "bench.py")],
        capture_output=True, text=True, timeout=60,
    )


class TempTreeTest(unittest.TestCase):
    with_stub_core = False

    def setUp(self):
        self.root = make_tree(self.with_stub_core)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)


class RefusalWithoutCoreTest(TempTreeTest):
    """Core absent: everything refuses with exit 2, fabricates nothing."""

    with_stub_core = False

    def test_bench_refuses_and_writes_nothing(self):
        proc = run_bench(self.root)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("refusing", proc.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(self.root, "bench", "results.json")))

    def test_cli_bench_refuses_and_writes_nothing(self):
        proc = run_cli(self.root, "bench")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(self.root, "bench", "results.json")))

    def test_cli_sim_refuses(self):
        proc = run_cli(self.root, "sim", "astrolabe", "single_latitude")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    def test_cli_demo_refuses(self):
        proc = run_cli(self.root, "demo")
        self.assertEqual(proc.returncode, 2, proc.stderr)


class StubCoreTest(TempTreeTest):
    """Stub core present: shape and exit-code contract hold."""

    with_stub_core = True

    def test_sim_prints_metrics_json(self):
        proc = run_cli(self.root, "sim", "astrolabe", "rapid_switch")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        metrics = json.loads(proc.stdout)
        self.assertTrue(METRIC_KEYS.issubset(metrics.keys()))
        self.assertEqual(metrics["policy"], "astrolabe")
        self.assertEqual(metrics["scenario"], "rapid_switch")
        self.assertEqual(metrics["queries"], 600)

    def test_sim_seed_and_queries_options(self):
        proc = run_cli(self.root, "sim", "digital", "equator",
                       "--seed", "7", "--queries=25")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["queries"], 25)

    def test_sim_unknown_policy_is_runtime_error(self):
        proc = run_cli(self.root, "sim", "nope", "equator")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    def test_sim_unknown_scenario_is_runtime_error(self):
        proc = run_cli(self.root, "sim", "digital", "nope")
        self.assertEqual(proc.returncode, 1, proc.stderr)

    def test_demo_runs(self):
        proc = run_cli(self.root, "demo")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for policy in ("digital", "astrolabe", "astrolabe_fine",
                       "astrolabe_lazy"):
            self.assertIn(policy, proc.stdout)

    def test_bench_writes_results_shape(self):
        proc = run_bench(self.root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = os.path.join(self.root, "bench", "results.json")
        with open(path) as fh:
            results = json.load(fh)
        self.assertIsInstance(results, dict)
        self.assertTrue(results)
        for per_scenario in results.values():
            self.assertIsInstance(per_scenario, dict)
            for metrics in per_scenario.values():
                self.assertTrue(METRIC_KEYS.issubset(metrics.keys()))

    def test_cli_bench_writes_results(self):
        proc = run_cli(self.root, "bench")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.root, "bench", "results.json")))


class UsageTest(TempTreeTest):
    """Usage errors exit 2 regardless of core presence."""

    with_stub_core = False

    def test_no_args(self):
        self.assertEqual(run_cli(self.root).returncode, 2)

    def test_unknown_command(self):
        self.assertEqual(run_cli(self.root, "frobnicate").returncode, 2)

    def test_help_exits_zero(self):
        proc = run_cli(self.root, "--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("sim", proc.stdout)

    def test_sim_wrong_arity(self):
        self.assertEqual(run_cli(self.root, "sim", "digital").returncode, 2)
        self.assertEqual(
            run_cli(self.root, "sim", "a", "b", "c").returncode, 2)

    def test_sim_bad_option_value(self):
        proc = run_cli(self.root, "sim", "digital", "equator",
                       "--seed", "abc")
        self.assertEqual(proc.returncode, 2)

    def test_demo_rejects_arguments(self):
        self.assertEqual(run_cli(self.root, "demo", "extra").returncode, 2)


class BenchModuleMonkeypatchTest(unittest.TestCase):
    """bench.main with a monkeypatched stub core module (in-process)."""

    def load_bench(self):
        spec = importlib.util.spec_from_file_location(
            "astrolabe_bench_under_test", BENCH_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_main_writes_stub_results_to_redirected_path(self):
        bench = self.load_bench()
        stub = types.ModuleType("astrolabe.core")
        exec(compile(STUB_CORE, "stub_core", "exec"), stub.__dict__)
        package = types.ModuleType("astrolabe")
        package.core = stub
        saved = {name: sys.modules.get(name)
                 for name in ("astrolabe", "astrolabe.core")}
        sys.modules["astrolabe"] = package
        sys.modules["astrolabe.core"] = stub
        try:
            with tempfile.TemporaryDirectory() as tmp:
                bench.RESULTS_PATH = os.path.join(tmp, "results.json")
                self.assertEqual(bench.main([]), 0)
                with open(bench.RESULTS_PATH) as fh:
                    results = json.load(fh)
                self.assertIn("digital", results)
                self.assertTrue(METRIC_KEYS.issubset(
                    results["digital"]["single_latitude"].keys()))
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module

    def test_main_rejects_arguments(self):
        bench = self.load_bench()
        self.assertEqual(bench.main(["extra"]), 2)


class RepositoryFilesTest(unittest.TestCase):
    """Files Slice B owes the repo, independent of the core."""

    def test_bin_is_executable_with_shebang(self):
        mode = os.stat(BIN_PATH).st_mode
        self.assertTrue(mode & stat.S_IXUSR, "bin/astrolabe not executable")
        with open(BIN_PATH) as fh:
            self.assertTrue(fh.readline().startswith("#!"))

    def test_bin_help_runs_directly(self):
        proc = subprocess.run([BIN_PATH, "--help"], capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("usage:", proc.stdout)

    def test_spec_covers_contract_topics(self):
        with open(SPEC_PATH) as fh:
            spec = fh.read()
        for needle in (
            "not an IETF", "rete", "plate",
            "r     = tan((90 - alt) / 2)",
            "azimuth", "swap", "latitude",
            "wrong-plate", "stale", "precision lying",
            "digital wins accuracy", "invented",
            "astrolabe_lazy", "15 degrees",
            "above 5 degrees",
        ):
            self.assertIn(needle.lower(), spec.lower(), needle)

    def test_results_json_shape_if_present(self):
        if not os.path.exists(RESULTS_PATH):
            self.skipTest("no bench/results.json yet (integration "
                          "generates it); shape checked only if present")
        with open(RESULTS_PATH) as fh:
            results = json.load(fh)
        self.assertIsInstance(results, dict)
        self.assertTrue(results)


if __name__ == "__main__":
    unittest.main()
