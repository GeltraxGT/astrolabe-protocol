"""Static checks for the Slice C web demo (web/)."""
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
WEB = os.path.join(ROOT, "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class DemoFilesTest(unittest.TestCase):
    def test_files_exist(self):
        for name in ("index.html", "astrolabe.js", "style.css"):
            self.assertTrue(os.path.isfile(os.path.join(WEB, name)), name)

    def test_no_external_resources(self):
        for name in ("index.html", "astrolabe.js", "style.css"):
            text = read(name)
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotRegex(text, r'(?:src|href)\s*=\s*["\']//', name)
            self.assertNotIn("@import", text, name)
            self.assertNotRegex(text, r"url\(\s*['\"]?https?:", name)

    def test_local_assets_referenced(self):
        html = read("index.html")
        self.assertIn('href="style.css"', html)
        self.assertIn('src="astrolabe.js"', html)


class DemoControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.js = read("astrolabe.js")

    def test_canvas_and_loading_state(self):
        self.assertIn("<canvas", self.html)
        self.assertIn('id="astrolabe"', self.html)
        self.assertIn('id="loading"', self.html)
        # loading state removed on init
        self.assertIn('$("loading").remove()', self.js)

    def test_policy_toggle(self):
        for value in ("digital", "astrolabe", "lazy"):
            self.assertIn(f'value="{value}"', self.html)
        self.assertIn("Digital", self.html)
        self.assertIn("Lazy", self.html)

    def test_latitude_plate_selector(self):
        self.assertIn('id="latitude"', self.html)
        self.assertIn("Plate in the instrument", self.html)
        self.assertIn("swapAnim", self.js)  # swap animation

    def test_counters_in_words(self):
        for label in ("Queries taken", "Mean altitude error", "Worst altitude error",
                      "Mean latency", "Total cost", "Plate swaps", "Plates built"):
            self.assertIn(label, self.html)
        for unit in ("degrees", "ticks per query", "swaps"):
            self.assertIn(unit, self.js)

    def test_labelled_simulation_and_honesty(self):
        self.assertIn("in-browser simulation", self.html)
        self.assertIn("not bench results", self.html)
        self.assertIn("digital always wins on accuracy", self.html.lower())

    def test_keyboard_and_reduced_motion(self):
        self.assertIn('tabindex="0"', self.html)
        self.assertIn("ArrowRight", self.js)
        self.assertIn("prefers-reduced-motion", self.js)
        self.assertIn("prefers-reduced-motion", read("style.css"))

    def test_miniature_model_present(self):
        # exact trig + plate-grid approximation, not canned numbers
        self.assertIn("exactAltAz", self.js)
        self.assertIn("plateLookup", self.js)
        self.assertIn("buildPlate", self.js)
        self.assertIn("almucantar", self.html.lower())
        self.assertIn("rete", self.html.lower())


if __name__ == "__main__":
    unittest.main()
