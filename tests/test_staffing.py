"""Regression checks for interchangeable optimal rosters in case 07."""
import csv
from pathlib import Path
import shutil
import tempfile
import unittest

from tools.reproduce import compare, compare_staffing


RESULTS = Path(__file__).resolve().parents[1] / "projects" / "07-staffing" / "results"


class StaffingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.copy = Path(temp.name)
        for file in RESULTS.glob("*.csv"):
            shutil.copyfile(file, self.copy / file.name)

    def edit(self, changes, name="roster.csv"):
        path = self.copy / name
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        for old, new in changes:
            rows[rows.index(old.split(","))] = new.split(",")
        with path.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(rows)

    def test_equal_cost_swap_only_accepted_for_optimized_roster(self):
        # Two qualified workers with identical hours swap Monday morning roles.
        self.edit([("Regular,CP-SAT,Mon,Early,Pick,W02", "Regular,CP-SAT,Mon,Early,Pick,W01"),
                   ("Regular,CP-SAT,Mon,Early,Receive,W01", "Regular,CP-SAT,Mon,Early,Receive,W02")])
        compare_staffing(RESULTS, self.copy)
        with self.assertRaises(AssertionError):
            compare(RESULTS / "roster.csv", self.copy / "roster.csv")

    def test_manual_swap_still_fails(self):
        self.edit([("Regular,Manual,Tue,Early,Pick,W02", "Regular,Manual,Tue,Early,Pick,W01"),
                   ("Regular,Manual,Tue,Early,Receive,W01", "Regular,Manual,Tue,Early,Receive,W02")])
        with self.assertRaisesRegex(AssertionError, "Manual roster"):
            compare_staffing(RESULTS, self.copy)

    def test_verify_both_ledgers(self):
        start = "Regular,CP-SAT,Mon,Early,Pick,W02"
        for change, reason in [
            ("Mon,Early,Pick,W99", "unknown worker"),
            ("Mon,Early,Pick,W03", "unqualified"),
            ("Mon,Early,Pick,W06", "unavailable"),
            ("Mon,Early,Pick,W01", "double shift"),
            ("Mon,Early,Receive,W02", "coverage"),
            ("Mon,Early,Pick,Agency", "payroll"),
        ]:
            with self.subTest(change=change):
                changed = "Regular,CP-SAT," + change
                self.edit([(start, changed)])
                for pair in [(RESULTS, self.copy), (self.copy, RESULTS)]:
                    with self.assertRaisesRegex(AssertionError, reason):
                        compare_staffing(*pair)
                self.edit([(changed, start)])

    def test_late_to_early(self):
        self.edit([("Regular,CP-SAT,Tue,Early,Pick,W02", "Regular,CP-SAT,Tue,Early,Pick,W05")])
        with self.assertRaisesRegex(AssertionError, "rest"):
            compare_staffing(RESULTS, self.copy)

    def test_seven_days(self):
        self.edit([("Regular,CP-SAT,Sat,Late,Dispatch,W02", "Regular,CP-SAT,Sat,Late,Dispatch,W04"),
                   ("Regular,CP-SAT,Sun,Late,Dispatch,W10", "Regular,CP-SAT,Sun,Late,Dispatch,W04")])
        with self.assertRaisesRegex(AssertionError, "weekly limit"):
            compare_staffing(RESULTS, self.copy)

    def test_evidence_and_proof_of_optimality(self):
        row = "Regular,CP-SAT,76,13812,8,0,OPTIMAL,13812.0,0.0"
        for before, after, reason in [
            ("OPTIMAL", "FEASIBLE", "optimality"),
            ("13812.0", "13811.0", "optimality"),
            (",0.0", ",0.1", "optimality"),
            (",8,0,", ",0,0,", "overtime"),
            (",8,0,", ",8,1,", "agency"),
        ]:
            with self.subTest(field=before):
                altered = row.replace(before, after)
                self.edit([(row, altered)], "comparison.csv")
                with self.assertRaisesRegex(AssertionError, "comparison.csv"):
                    compare_staffing(RESULTS, self.copy)
                with self.assertRaisesRegex(AssertionError, reason):
                    compare_staffing(self.copy, self.copy)
                self.edit([(altered, row)], "comparison.csv")
