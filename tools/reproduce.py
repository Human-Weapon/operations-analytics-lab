"""Rebuild every core study and verify fresh outputs against the committed evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from math import isclose
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def equal(a, b):
    if a == b:
        return True
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    try:
        return isclose(float(a), float(b), rel_tol=1e-7, abs_tol=1e-9)
    except (ValueError, TypeError):
        return False


def compare(file, twin):
    if file.suffix == ".json":
        assert equal(json.loads(file.read_text()), json.loads(twin.read_text())), file.name
    else:
        with file.open(encoding="utf-8-sig", newline="") as a, twin.open(encoding="utf-8-sig", newline="") as b:
            for index, (left, right) in enumerate(zip(csv.reader(a), csv.reader(b), strict=True), 1):
                assert equal(left, right), (file.name, index, left, right)


def check(folder):
    reports = [file for file in folder.rglob("*") if file.suffix in {".csv", ".json"}
               and file.parent.name in {"data", "results"} and file.name != "minitab.csv"]
    assert reports
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / folder.name
        def skip_generated(parent, files):
            if Path(parent).name in {"results", "data"}:
                return [f for f in files if f != "minitab.csv"]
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
        for report in reports:
            compare(report, copy / report.relative_to(folder))
        if folder.name.startswith("03-"):
            dashboard = Path("results/dashboard.html")
            assert (folder / dashboard).read_text(encoding="utf-8") == (copy / dashboard).read_text(encoding="utf-8")
    return f"PASS  {folder.name:<32} {len(reports):>2} reproduced tables"


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run Python with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2, choices=[1, 2, 3, 4])
    parser.add_argument("cases", nargs="*", type=int, choices=None, help="Case numbers, default all")
    args = parser.parse_args()
    folders = sorted(path.parent for path in (ROOT / "projects").glob("*/run.py"))
    requested = set(args.cases or range(1, 16))
    folders = [p for p in folders if int(p.name[:2]) in requested]
    if len(folders) != len(requested):
        raise SystemExit("Expected one case folder per requested number (1 to 15).")
    with ThreadPoolExecutor(args.jobs) as pool:
        for result in pool.map(check, folders):
            print(result, flush=True)
