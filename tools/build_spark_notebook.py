"""Create a portable Spark notebook from the source used in both SQL tests."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "projects" / "09-incremental-pipeline"


def function(filename, name):
    source = (ROOT / filename).read_text(encoding="utf-8")
    return next(ast.get_source_segment(source, node) for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name == name)


def cell(kind, label, source):
    result = {"cell_type": kind, "id": label, "metadata": {}, "source": source.splitlines(True)}
    if kind == "code":
        result.update(execution_count=None, outputs=[])
    return result


cells = [
    cell("markdown", "scope", "# Replaying synthetic receipt revisions\n\nRun with a Python Spark session named `spark`, as in a Fabric Spark notebook. Four simulated batches, no file paths, credentials or external inputs. The temporary view exists only for the session. Use a new session for the example."),
    cell("code", "source", "import random\nimport pandas as pd\n\n" + function("run.py", "batches")),
    cell("markdown", "decision", "## Resolve updates before filtering tombstones\n\nA late revision must not restore a deleted receipt. The expected result is computed independently in Python."),
    cell("code", "reference", function("run.py", "reference")),
    cell("code", "query", 'CURRENT = """\n' + (ROOT / "current.sql").read_text(encoding="utf-8") + '\n"""'),
    cell("code", "comparison", function("check_spark.py", "verify") +
         "\n\nsummary = verify(spark)\nassert summary['current_receipts'] == 2737\nassert summary['total_cents'] == 16595483\nprint(summary)"),
    cell("markdown", "outcome", "The expected value is USD 165,954.83 across 2,737 receipts. See the companion DuckDB runner for the transactional rollback and replay checks.")
]
notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
             "name": "python3"}}, "nbformat": 4, "nbformat_minor": 5}
(ROOT / "spark_receipts.ipynb").write_text(json.dumps(notebook, indent=1) + "\n", encoding="utf-8")
