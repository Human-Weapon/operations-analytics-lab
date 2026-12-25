"""Rebuild every core study and verify fresh outputs against the committed evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from decimal import Decimal
from math import isclose, isfinite
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DECIMAL = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+(?:[eE][+-]?\d+)?|[eE][+-]?\d+)")
ARCHIVED = Path("results/minitab.csv")


def equal(a, b):
    """JSON types matter, including booleans, integer counts and quoted IDs."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if isinstance(a, float):
        return isfinite(a) and isfinite(b) and isclose(a, b, rel_tol=0, abs_tol=1e-9)
    return a == b


def same_field(a, b):
    if a == b:
        return True
    if not (DECIMAL.fullmatch(a) and DECIMAL.fullmatch(b)):
        return False
    # A one-cent difference must fail even for a large ledger.
    return abs(Decimal(a) - Decimal(b)) <= Decimal("1e-9")


def compare(file, twin):
    if file.suffix == ".json":
        assert equal(json.loads(file.read_text(encoding="utf-8")),
                     json.loads(twin.read_text(encoding="utf-8"))), file.name
    else:
        with file.open(encoding="utf-8-sig", newline="") as a, twin.open(encoding="utf-8-sig", newline="") as b:
            first, second = csv.reader(a), csv.reader(b)
            header = next(first, None)
            assert header and header == next(second, None), (file.name, "header mismatch")
            for index, (left, right) in enumerate(zip(first, second, strict=True), 2):
                assert len(left) == len(right) == len(header), (file.name, index, "row width")
                for field, x, y in zip(header, left, right):
                    assert same_field(x, y), (file.name, index, field, x, y)


def select_cases(root, requested):
    """Use the published index as a second inventory, even for partial runs."""
    base = root / "projects"
    index = (root / "README.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"\]\(projects/(\d{2}-[\w-]+)/\)", index))
    actual = {p.name for p in base.iterdir() if p.is_dir() and re.match(r"^\d+-", p.name)}
    if not actual or listed != actual:
        raise ValueError(f"Project index mismatch: {sorted(listed ^ actual)}")
    cases = {}
    for name in sorted(actual):
        folder = base / name
        number = int(name.split("-")[0])
        if number in cases:
            raise ValueError(f"Duplicate case number: {number}")
        for entry in ("README.md", "run.py"):
            if not (folder / entry).is_file():
                raise ValueError(f"Missing {folder / entry}")
        cases[number] = folder
    if set(cases) != set(range(1, max(cases) + 1)):
        raise ValueError(f"Nonconsecutive case numbers: {sorted(cases)}")
    chosen = set(requested or cases)
    if chosen - cases.keys():
        raise ValueError(f"Unknown case numbers: {sorted(chosen - cases.keys())}")
    return [cases[n] for n in sorted(chosen)]


def tables(folder):
    return {p.relative_to(folder) for area in ("data", "results")
            for p in (folder / area).rglob("*") if p.is_file() and p.suffix in {".csv", ".json"}
            and not (folder.name.startswith("06-") and p.relative_to(folder) == ARCHIVED)}


def check(folder):
    reports = tables(folder)
    assert reports, f"Missing published tables for {folder.name}"
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / folder.name
        def skip_generated(parent, files):
            if Path(parent) in (folder / "results", folder / "data"):
                return [f for f in files if not (folder.name.startswith("06-")
                        and Path(parent) / f == folder / ARCHIVED)]
            return ["__pycache__", "powerbi"]
        shutil.copytree(folder, copy, ignore=skip_generated)
        commands = [["run.py"]]
        if folder.name.startswith("01-"):
            commands.append(["a3.py"])
        if folder.name.startswith("03-"):
            commands.append(["dashboard.py"])
        if folder.name.startswith("05-"):
            commands.append(["validate.py"])
        if folder.name.startswith("06-"):
            commands[0].append("--verify")
        if folder.name.startswith("15-"):
            commands.append(["run.py", "--engine", "duckdb", "--verify"])
        for command in commands:
            subprocess.run([sys.executable, "-B", *command], cwd=copy, check=True,
                           stdout=subprocess.DEVNULL)
        fresh = tables(copy)
        assert fresh == reports, (folder.name, "table inventory differs", sorted(fresh ^ reports))
        for report in sorted(reports):
            compare(folder / report, copy / report)
        for prefix, name in (("03-", "dashboard.html"), ("18-", "build.sql")):
            if folder.name.startswith(prefix):
                asset = Path("results") / name
                assert (folder / asset).read_text(encoding="utf-8") == (copy / asset).read_text(encoding="utf-8"), name
    return f"PASS  {folder.name:<32} {len(reports):>2} reproduced tables"


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run Python with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2, choices=[1, 2, 3, 4])
    parser.add_argument("cases", nargs="*", type=int, choices=None, help="Case numbers, default all")
    args = parser.parse_args()
    try:
        folders = select_cases(ROOT, args.cases)
    except ValueError as error:
        parser.error(str(error))
    with ThreadPoolExecutor(args.jobs) as pool:
        for result in pool.map(check, folders):
            print(result, flush=True)
