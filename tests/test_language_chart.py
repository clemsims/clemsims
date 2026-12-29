import sys
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from update_language_chart import aggregate_languages, render_svg


class LanguageChartTests(unittest.TestCase):
    def test_orders_languages_by_size(self):
        self.assertEqual(
            aggregate_languages({"Python": 10, "Swift": 30, "Shell": 5}),
            [("Swift", 30), ("Python", 10), ("Shell", 5)],
        )

    def test_groups_languages_after_seven_as_other(self):
        totals = {f"Lang{i}": 10 - i for i in range(9)}
        rows = aggregate_languages(totals)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[-1], ("Other", 5))

    def test_prior_hidden_languages_are_excluded(self):
        rows = aggregate_languages({"Swift": 80, "TypeScript": 10, "Procfile": 10})
        self.assertEqual(rows, [("Swift", 80)])

    def test_rendered_svg_is_well_formed_and_contains_percentages(self):
        svg = render_svg({"Swift": 75, "Python": 25}, 4, "2026-12-29 08:00 UTC")
        root = ET.fromstring(svg)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        text = "".join(root.itertext())
        self.assertIn("Swift", text)
        self.assertIn("75.0%", text)
        self.assertIn("4 public repositories", text)

    def test_empty_language_data_still_renders_valid_svg(self):
        root = ET.fromstring(render_svg({}, 0, "2026-12-29 08:00 UTC"))
        text = "".join(root.itertext())
        self.assertIn("No language data found yet", text)


if __name__ == "__main__":
    unittest.main()
