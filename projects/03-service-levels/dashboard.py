"""Package the small, anonymous service summary as a portable offline dashboard."""
from pathlib import Path
import csv
import json
from collections import Counter

ROOT = Path(__file__).resolve().parent
counts = Counter()
with (ROOT / "results/tickets.csv").open(encoding="utf-8", newline="") as stream:
    for row in csv.DictReader(stream):
        key = (row["team"], row["priority"], row["issue"], int(row["reopened"]), int(row["breach"]))
        counts[key] += 1
assert sum(counts.values()) == 1800
summary = [[*key, n] for key, n in sorted(counts.items())]
template = (ROOT / "dashboard.html.in").read_text(encoding="utf-8")
payload = json.dumps(summary, separators=(",", ":")).replace("<", "\\u003c")
assert template.count("/*DATA*/") == 1
(ROOT / "results/dashboard.html").write_text(template.replace("/*DATA*/", payload), encoding="utf-8")
