"""Regression tests for the portfolio's evidence checks. All fixtures are temporary."""
import tempfile
import unittest
from pathlib import Path

from tools.reproduce import check, compare, equal, same_field, select_cases


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "projects"
        self.base.mkdir()

    def add_case(self, name, *, listed=True):
        folder = self.base / name
        folder.mkdir()
        (folder / "README.md").write_text("fixture")
        (folder / "run.py").write_text(
            "from pathlib import Path\n"
            "Path('results').mkdir(exist_ok=True)\n"
            "Path('results/input.csv').write_text('id,cents\\n01,17\\n')\n"
            "Path('results/net.csv').write_text('cents\\n17\\n')\n"
        )
        if listed:
            with (self.root / "README.md").open("a", encoding="utf-8") as index:
                index.write(f"[Case](projects/{name}/)\n")
        return folder

    def test_all_indexed_cases_including_new_ones(self):
        cases = [self.add_case(f"{n:02d}-sample") for n in range(1, 18)]
        self.assertEqual(select_cases(self.root, []), cases)
        self.assertEqual(select_cases(self.root, [16, 2]), [cases[1], cases[15]])
        with self.assertRaisesRegex(ValueError, "Unknown case"):
            select_cases(self.root, [18])

    def test_duplicate_id_or_missing_case(self):
        self.add_case("01-first")
        self.add_case("03-third")
        with self.assertRaisesRegex(ValueError, "Nonconsecutive"):
            select_cases(self.root, [])
        self.add_case("01-second")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            select_cases(self.root, [1])

    def test_index_mismatch_and_missing_entrypoint(self):
        case = self.add_case("01-first")
        (case / "run.py").rename(case / "example.py")
        with self.assertRaisesRegex(ValueError, "Missing"):
            select_cases(self.root, [])
        self.add_case("02-second", listed=False)
        with self.assertRaisesRegex(ValueError, "index mismatch"):
            select_cases(self.root, [])

    def test_bidirectional_table_inventory(self):
        case = self.add_case("02-fixture")
        out = case / "results"
        out.mkdir()
        (out / "net.csv").write_text("cents\n17\n")
        with self.assertRaisesRegex(AssertionError, "input.csv"):
            check(case)
        (out / "input.csv").write_text("id,cents\n01,17\n")
        self.assertIn("PASS", check(case))
        (out / "obsolete.csv").write_text("old\n13\n")
        with self.assertRaisesRegex(AssertionError, "obsolete.csv"):
            check(case)

    def test_integer_amounts_ids_and_fractional_measurements(self):
        self.assertFalse(same_field("650506069", "650506134"))
        self.assertFalse(same_field("6505060.69", "6505060.70"))
        self.assertFalse(same_field("00042", "42"))
        self.assertFalse(same_field("1", "1.0"))
        self.assertTrue(same_field("1.0", "1.0000000001"))
        self.assertFalse(same_field("1.0", "1.0000001"))

    def test_nested_types(self):
        for other in [1, 1.0, "1"]:
            self.assertFalse(equal({"pass": [True]}, {"pass": [other]}))
        self.assertFalse(equal(float("inf"), float("inf")))
        self.assertTrue(equal({"value": [0.123]}, {"value": [0.12300000001]}))

    def test_csv_header_and_row_width(self):
        a, b = self.root / "a.csv", self.root / "b.csv"
        a.write_text("1.00,id\n0.33,A\n")
        b.write_text("1.0,id\n0.33,A\n")
        with self.assertRaisesRegex(AssertionError, "header mismatch"):
            compare(a, b)
        for file in [a, b]:
            file.write_text("total,id\n0.33\n")
        with self.assertRaisesRegex(AssertionError, "row width"):
            compare(a, b)
