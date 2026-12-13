import json
import math
import unittest

from astrolabe import (
    POLICIES,
    SCENARIOS,
    Plate,
    exact_alt_az,
    run_benchmark,
    run_simulation,
    stereographic_inverse,
    stereographic_project,
)
from astrolabe.core import _circular_diff_deg


class ExactAltAzTest(unittest.TestCase):
    def assertAltAz(self, lat, ha, dec, alt, az, places=9):
        got_alt, got_az = exact_alt_az(lat, ha, dec)
        self.assertAlmostEqual(got_alt, alt, places=places)
        self.assertAlmostEqual(_circular_diff_deg(got_az, az), 0.0, places=places)

    def test_meridian_south_in_northern_hemisphere(self):
        # Body on the meridian, declination below latitude: due south,
        # altitude 90 - |lat - dec|.
        self.assertAltAz(40.0, 0.0, 0.0, 50.0, 180.0)
        self.assertAltAz(51.5, 0.0, 10.0, 48.5, 180.0)

    def test_meridian_north_when_declination_above_latitude(self):
        # Declination greater than latitude: culminates north of zenith.
        self.assertAltAz(40.0, 0.0, 60.0, 70.0, 0.0)

    def test_meridian_north_in_southern_hemisphere(self):
        self.assertAltAz(-45.0, 0.0, 0.0, 45.0, 0.0)
        self.assertAltAz(-33.9, 0.0, -10.0, 66.1, 0.0)

    def test_zenith_when_declination_equals_latitude(self):
        alt, _az = exact_alt_az(40.0, 0.0, 40.0)
        self.assertAlmostEqual(alt, 90.0, places=9)

    def test_equator_rise_and_set(self):
        # Equatorial body at the equator rises due east, sets due west,
        # passes overhead at noon.
        self.assertAltAz(0.0, -90.0, 0.0, 0.0, 90.0)
        self.assertAltAz(0.0, 90.0, 0.0, 0.0, 270.0)
        alt, _az = exact_alt_az(0.0, 0.0, 0.0)
        self.assertAlmostEqual(alt, 90.0, places=9)

    def test_equator_solstice_noon(self):
        # Declination +23.44 at equator noon: altitude 90-23.44, to the north.
        self.assertAltAz(0.0, 0.0, 23.44, 66.56, 0.0)

    def test_north_pole_altitude_equals_declination(self):
        for ha in (-170.0, -90.0, 0.0, 37.0, 179.0):
            alt, _az = exact_alt_az(90.0, ha, 30.0)
            self.assertAlmostEqual(alt, 30.0, places=9)

    def test_south_pole_altitude_equals_minus_declination(self):
        for ha in (-90.0, 0.0, 123.0):
            alt, _az = exact_alt_az(-90.0, ha, -30.0)
            self.assertAlmostEqual(alt, 30.0, places=9)

    def test_circumpolar_lower_culmination(self):
        # lat 60, dec +80: lower culmination due north at lat+dec-90 = 50.
        self.assertAltAz(60.0, 180.0, 80.0, 50.0, 0.0)
        # Upper culmination also north (dec > lat) at 90-|lat-dec| = 70.
        self.assertAltAz(60.0, 0.0, 80.0, 70.0, 0.0)

    def test_below_horizon(self):
        # Equatorial body at local midnight from lat 40: 50 deg below the
        # northern horizon.
        self.assertAltAz(40.0, 180.0, 0.0, -50.0, 0.0)

    def test_morning_afternoon_symmetry(self):
        for lat, dec in ((40.0, 10.0), (-20.0, -35.0), (0.0, 60.0)):
            for ha in (15.0, 60.0, 120.0):
                alt_am, az_am = exact_alt_az(lat, -ha, dec)
                alt_pm, az_pm = exact_alt_az(lat, ha, dec)
                self.assertAlmostEqual(alt_am, alt_pm, places=12)
                self.assertAlmostEqual(
                    _circular_diff_deg(az_am, 360.0 - az_pm), 0.0, places=9
                )

    def test_ranges_over_grid(self):
        for lat in (-90.0, -45.0, 0.0, 40.0, 85.0, 90.0):
            for ha in range(-180, 181, 15):
                for dec in range(-90, 91, 15):
                    alt, az = exact_alt_az(lat, float(ha), float(dec))
                    self.assertGreaterEqual(alt, -90.0)
                    self.assertLessEqual(alt, 90.0)
                    self.assertGreaterEqual(az, 0.0)
                    self.assertLess(az, 360.0)


class StereographicTest(unittest.TestCase):
    def test_known_points(self):
        # Zenith -> origin; horizon -> r = 1, north +y, east +x.
        self.assertEqual(stereographic_project(90.0, 123.0), (0.0, 0.0))
        x, y = stereographic_project(0.0, 0.0)
        self.assertAlmostEqual(x, 0.0, places=12)
        self.assertAlmostEqual(y, 1.0, places=12)
        x, y = stereographic_project(0.0, 90.0)
        self.assertAlmostEqual(x, 1.0, places=12)
        self.assertAlmostEqual(y, 0.0, places=12)
        x, y = stereographic_project(0.0, 180.0)
        self.assertAlmostEqual(y, -1.0, places=12)
        # alt 45 north: r = tan(22.5 deg).
        x, y = stereographic_project(45.0, 0.0)
        self.assertAlmostEqual(y, math.tan(math.radians(22.5)), places=12)

    def test_inverse_known_points(self):
        self.assertEqual(stereographic_inverse(0.0, 0.0), (90.0, 0.0))
        alt, az = stereographic_inverse(0.0, 1.0)
        self.assertAlmostEqual(alt, 0.0, places=12)
        self.assertAlmostEqual(az, 0.0, places=12)
        alt, az = stereographic_inverse(1.0, 0.0)
        self.assertAlmostEqual(alt, 0.0, places=12)
        self.assertAlmostEqual(az, 90.0, places=12)

    def test_round_trip(self):
        for alt in (-60.0, -45.0, -10.0, 0.0, 20.0, 45.0, 80.0, 89.0):
            for az in (0.0, 1.0, 45.0, 90.0, 179.0, 180.0, 270.0, 359.0):
                x, y = stereographic_project(alt, az)
                got_alt, got_az = stereographic_inverse(x, y)
                self.assertAlmostEqual(got_alt, alt, places=9)
                self.assertAlmostEqual(
                    _circular_diff_deg(got_az, az), 0.0, places=9
                )


class PlateTest(unittest.TestCase):
    def test_attributes_and_node_count(self):
        plate = Plate(40.0)
        self.assertEqual(plate.lat_deg, 40.0)
        self.assertEqual(plate.step_deg, 5.0)
        # HA: 360/5+1 = 73 nodes; dec: 150/5+1 = 31 nodes.
        self.assertEqual(plate.node_count, 73 * 31)
        self.assertAlmostEqual(plate.build_cost, plate.node_count / 100.0)
        fine = Plate(40.0, step_deg=2.5)
        self.assertEqual(fine.node_count, 145 * 61)
        self.assertGreater(fine.build_cost, plate.build_cost)

    def test_node_exactness(self):
        for lat, step in ((40.0, 5.0), (0.0, 5.0), (85.0, 2.5), (-33.9, 5.0)):
            plate = Plate(lat, step_deg=step)
            ha = -180.0
            while ha <= 180.0:
                dec = -75.0
                while dec <= 75.0:
                    alt, az = plate.lookup(ha, dec)
                    exact_alt, exact_az = exact_alt_az(lat, ha, dec)
                    self.assertAlmostEqual(alt, exact_alt, places=9)
                    # Azimuth is undefined at the zenith/nadir; skip it
                    # there (e.g. equator plate, HA 180, dec 0 is nadir).
                    if abs(exact_alt) < 89.999999:
                        self.assertAlmostEqual(
                            _circular_diff_deg(az, exact_az), 0.0, places=7
                        )
                    dec += step * 3  # sample nodes, incl. both dec edges
                ha += step * 4

    def test_interpolation_error_small_between_nodes(self):
        plate = Plate(40.0, step_deg=5.0)
        worst = 0.0
        ha = -177.5
        while ha < 180.0:
            dec = -72.5
            while dec < 75.0:
                alt, _az = plate.lookup(ha, dec)
                exact_alt, _exact_az = exact_alt_az(40.0, ha, dec)
                worst = max(worst, abs(alt - exact_alt))
                dec += 5.0
            ha += 5.0
        # Bilinear unit-vector interpolation at 5 deg: well under 0.1 deg,
        # but not exact.
        self.assertGreater(worst, 0.0)
        self.assertLess(worst, 0.1)

    def test_error_grows_with_step(self):
        def mean_alt_error(step):
            plate = Plate(40.0, step_deg=step)
            total, count = 0.0, 0
            ha = -171.3
            while ha < 180.0:
                dec = -63.7
                while dec < 75.0:
                    alt, _az = plate.lookup(ha, dec)
                    exact_alt, _exact_az = exact_alt_az(40.0, ha, dec)
                    total += abs(alt - exact_alt)
                    count += 1
                    dec += 7.3
                ha += 11.1
            return total / count

        coarse = mean_alt_error(10.0)
        medium = mean_alt_error(5.0)
        fine = mean_alt_error(2.5)
        self.assertGreater(coarse, medium)
        self.assertGreater(medium, fine)
        # Roughly quadratic in step: halving the step quarters the error
        # (allow generous slack for the sampled points).
        self.assertLess(fine, medium / 2.0)

    def test_hour_angle_wraps(self):
        plate = Plate(40.0)
        self.assertEqual(plate.lookup(190.0, 10.0), plate.lookup(-170.0, 10.0))
        self.assertEqual(plate.lookup(540.0, 10.0), plate.lookup(180.0, 10.0))

    def test_declination_clamps_to_plate_edge(self):
        plate = Plate(40.0)
        self.assertEqual(plate.lookup(30.0, 90.0), plate.lookup(30.0, 75.0))
        self.assertEqual(plate.lookup(30.0, -90.0), plate.lookup(30.0, -75.0))
        # The clamp is a real error vs. exact, not a silent correction.
        alt, _az = plate.lookup(0.0, 85.0)
        exact_alt, _exact_az = exact_alt_az(40.0, 0.0, 85.0)
        self.assertGreater(abs(alt - exact_alt), 1.0)

    def test_wrong_plate_error(self):
        # Reading a 40-degree plate at true latitude 51.5: errors of order
        # the 11.5-degree latitude difference, not interpolation noise.
        plate = Plate(40.0)
        alt, _az = plate.lookup(0.0, 0.0)
        exact_alt, _exact_az = exact_alt_az(51.5, 0.0, 0.0)
        self.assertGreater(abs(alt - exact_alt), 10.0)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            Plate(91.0)
        with self.assertRaises(ValueError):
            Plate(40.0, step_deg=0.0)
        with self.assertRaises(ValueError):
            Plate(40.0, step_deg=-5.0)


class SimulationTest(unittest.TestCase):
    def test_digital_is_exact_and_priced(self):
        for scenario in SCENARIOS:
            result = run_simulation("digital", scenario)
            self.assertEqual(result["mean_alt_error_deg"], 0.0)
            self.assertEqual(result["max_alt_error_deg"], 0.0)
            self.assertEqual(result["mean_az_error_deg"], 0.0)
            self.assertEqual(result["within_half_degree"], 1.0)
            self.assertEqual(result["mean_latency_ticks"], 10.0)
            self.assertEqual(result["total_cost_ticks"], 6000.0)
            self.assertEqual(result["swaps"], 0)
            self.assertEqual(result["plate_builds"], 0)

    def test_metrics_shape_and_json(self):
        result = run_simulation("astrolabe", "single_latitude")
        self.assertEqual(
            set(result),
            {
                "policy",
                "scenario",
                "queries",
                "mean_alt_error_deg",
                "max_alt_error_deg",
                "mean_az_error_deg",
                "within_half_degree",
                "mean_latency_ticks",
                "total_cost_ticks",
                "swaps",
                "plate_builds",
            },
        )
        json.dumps(result)  # must be JSON-serialisable
        self.assertEqual(result["policy"], "astrolabe")
        self.assertEqual(result["scenario"], "single_latitude")
        self.assertEqual(result["queries"], 600)

    def test_single_latitude_plate_beats_digital_latency(self):
        result = run_simulation("astrolabe", "single_latitude")
        self.assertEqual(result["swaps"], 0)
        self.assertEqual(result["plate_builds"], 1)
        # 600 lookups at 1 tick + one build of 2263/100 ticks.
        self.assertAlmostEqual(result["total_cost_ticks"], 600 + 22.63)
        self.assertLess(result["mean_latency_ticks"], 10.0)
        self.assertGreater(result["mean_alt_error_deg"], 0.0)
        self.assertLess(result["mean_alt_error_deg"], 0.05)
        self.assertEqual(result["within_half_degree"], 1.0)

    def test_fine_plate_more_accurate_more_expensive(self):
        coarse = run_simulation("astrolabe", "single_latitude")
        fine = run_simulation("astrolabe_fine", "single_latitude")
        self.assertLess(fine["mean_alt_error_deg"], coarse["mean_alt_error_deg"])
        self.assertGreater(fine["total_cost_ticks"], coarse["total_cost_ticks"])
        # 600 lookups + one fine build of 8845/100 ticks.
        self.assertAlmostEqual(fine["total_cost_ticks"], 600 + 88.45)

    def test_swap_counts(self):
        # Occasional travel: 4 latitude blocks of 150 -> 3 swaps, 4 builds.
        result = run_simulation("astrolabe", "occasional_travel")
        self.assertEqual(result["swaps"], 3)
        self.assertEqual(result["plate_builds"], 4)
        # Frequent switch: 30 blocks of 20 cycling 5 latitudes -> 29 swaps,
        # but only 5 builds (cached plates are reused, not rebuilt).
        result = run_simulation("astrolabe", "frequent_switch")
        self.assertEqual(result["swaps"], 29)
        self.assertEqual(result["plate_builds"], 5)
        # Rapid switch: latitude alternates every query -> 599 swaps, and
        # swap cost swamps the lookup saving (honest loss vs. digital).
        result = run_simulation("astrolabe", "rapid_switch")
        self.assertEqual(result["swaps"], 599)
        self.assertEqual(result["plate_builds"], 2)
        self.assertGreater(result["mean_latency_ticks"], 10.0)
        fine = run_simulation("astrolabe_fine", "rapid_switch")
        self.assertEqual(fine["swaps"], 599)
        self.assertGreater(fine["mean_latency_ticks"], result["mean_latency_ticks"])

    def test_lazy_wrong_plate_error(self):
        # Rapid switch 40 <-> 51.5 never reaches the 15-degree threshold:
        # lazy never swaps and reads the wrong plate half the time.
        lazy = run_simulation("astrolabe_lazy", "rapid_switch")
        eager = run_simulation("astrolabe", "rapid_switch")
        self.assertEqual(lazy["swaps"], 0)
        self.assertEqual(lazy["plate_builds"], 1)
        self.assertGreater(lazy["mean_alt_error_deg"], 1.0)
        self.assertGreater(lazy["mean_alt_error_deg"], 10 * eager["mean_alt_error_deg"])
        self.assertLess(lazy["within_half_degree"], 0.75)
        # ...but it is cheap: that is the trade it is making.
        self.assertLess(lazy["mean_latency_ticks"], eager["mean_latency_ticks"])

    def test_lazy_swaps_when_latitude_moves_far(self):
        # Occasional travel 40 -> 51.5 -> 35 stays lazy (within 15 deg of
        # the 40 plate); -33.9 forces exactly one swap.
        lazy = run_simulation("astrolabe_lazy", "occasional_travel")
        self.assertEqual(lazy["swaps"], 1)
        self.assertEqual(lazy["plate_builds"], 2)
        self.assertGreater(lazy["mean_alt_error_deg"], 0.5)
        # On a single latitude lazy is identical to eager.
        self.assertEqual(
            run_simulation("astrolabe_lazy", "single_latitude"),
            {**run_simulation("astrolabe", "single_latitude"),
             "policy": "astrolabe_lazy"},
        )

    def test_star_field_declination_saturation(self):
        # Declinations beyond the plate edge saturate: max error is large
        # and the fine plate does not fix it (it is a range limit, not a
        # resolution limit).
        coarse = run_simulation("astrolabe", "star_field")
        fine = run_simulation("astrolabe_fine", "star_field")
        self.assertGreater(coarse["max_alt_error_deg"], 1.0)
        self.assertGreater(fine["max_alt_error_deg"], 1.0)
        self.assertLess(coarse["within_half_degree"], 1.0)

    def test_equator_and_polar_scenarios(self):
        for scenario in ("equator", "polar"):
            result = run_simulation("astrolabe", scenario)
            self.assertEqual(result["swaps"], 0)
            self.assertEqual(result["plate_builds"], 1)
            self.assertLess(result["mean_alt_error_deg"], 0.05)

    def test_determinism(self):
        for policy in POLICIES:
            for scenario in SCENARIOS:
                self.assertEqual(
                    run_simulation(policy, scenario, seed=7),
                    run_simulation(policy, scenario, seed=7),
                )

    def test_seed_changes_trace(self):
        a = run_simulation("astrolabe", "single_latitude", seed=1)
        b = run_simulation("astrolabe", "single_latitude", seed=2)
        self.assertNotEqual(a["mean_alt_error_deg"], b["mean_alt_error_deg"])

    def test_queries_parameter(self):
        result = run_simulation("digital", "single_latitude", queries=10)
        self.assertEqual(result["queries"], 10)
        self.assertEqual(result["total_cost_ticks"], 100.0)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            run_simulation("analog", "single_latitude")
        with self.assertRaises(ValueError):
            run_simulation("digital", "moon")
        with self.assertRaises(ValueError):
            run_simulation("digital", "single_latitude", queries=0)


class BenchmarkTest(unittest.TestCase):
    def test_benchmark_shape(self):
        bench = run_benchmark(seeds=(42, 43))
        json.dumps(bench)
        self.assertEqual(bench["seeds"], [42, 43])
        self.assertEqual(set(bench["results"]), set(SCENARIOS))
        for scenario in SCENARIOS:
            self.assertEqual(set(bench["results"][scenario]), set(POLICIES))
            digital = bench["results"][scenario]["digital"]
            self.assertEqual(digital["mean_alt_error_deg"], 0.0)
            self.assertEqual(digital["mean_latency_ticks"], 10.0)

    def test_benchmark_deterministic_and_averaged(self):
        self.assertEqual(
            run_benchmark(seeds=(42, 43)), run_benchmark(seeds=(42, 43))
        )
        bench = run_benchmark(seeds=(42,))
        single = run_simulation("astrolabe", "rapid_switch", seed=42)
        averaged = bench["results"]["rapid_switch"]["astrolabe"]
        self.assertAlmostEqual(
            averaged["mean_alt_error_deg"], single["mean_alt_error_deg"]
        )
        self.assertAlmostEqual(averaged["swaps"], single["swaps"])

    def test_benchmark_rejects_empty_seeds(self):
        with self.assertRaises(ValueError):
            run_benchmark(seeds=())


if __name__ == "__main__":
    unittest.main()
