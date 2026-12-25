"""Check published data shared by independent studies and Power BI projects."""
import ast
import csv
from decimal import Decimal
import json
from pathlib import Path
import unittest


PROJECTS = Path(__file__).resolve().parents[1] / "projects"
# Each model imports one table. All fields outside the listed dimensions are integers.
REPORTS = {
    "02-stock-ledger": ("Inventory", "reconciliation.csv", {"sku", "site", "family", "action"}),
    "11-margin-bridge": ("Contribution", "bridge_cents.csv", {"sku", "family"}),
    "17-service-mix": ("Delivery", "service_mix.csv", {"site", "route"}),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


class CaseLinkTests(unittest.TestCase):
    def test_powerbi_data_matches_csv(self):
        expected = {PROJECTS / case / "powerbi" / f"{name}.SemanticModel" / "model.bim"
                    for case, (name, _, _) in REPORTS.items()}
        self.assertEqual(set(PROJECTS.glob("*/powerbi/*/model.bim")), expected,
                         "Check missing models or add new CSV mappings to REPORTS")
        for case, (name, filename, dimensions) in REPORTS.items():
            with self.subTest(case=case, csv=filename):
                folder = PROJECTS / case
                bi = folder / "powerbi"
                # Follow the project links so a disconnected model cannot pass.
                project = read_json(bi / f"{name}.pbip")
                report = bi / project["artifacts"][0]["report"]["path"]
                link = read_json(report / "definition.pbir")["datasetReference"]["byPath"]
                model = (report / link["path"] / "model.bim").resolve()
                self.assertEqual(model, bi / f"{name}.SemanticModel" / "model.bim")
                table, = read_json(model)["model"]["tables"]
                self.assertEqual(table["name"], name)
                part, = table["partitions"]
                self.assertEqual((part["mode"], part["source"]["type"]), ("import", "m"))
                query = part["source"]["expression"]
                with (folder / "results" / filename).open(encoding="utf-8-sig", newline="") as stream:
                    header, *rows = csv.reader(stream)
                self.assertTrue(rows, f"{filename} has no data")
                self.assertTrue(dimensions <= set(header), f"Missing dimensions in {filename}")
                columns = [(c["name"], c["sourceColumn"], c["dataType"]) for c in table["columns"]]
                self.assertEqual(columns, [(f, f, "string" if f in dimensions else "int64")
                                           for f in header], "Power BI column bindings or types")
                # The builder emits a typed M #table with one literal record per line.
                fields = ", ".join(f"{f} = " + ("text" if f in dimensions else "Int64.Type")
                                   for f in header)
                self.assertEqual(query[0], f"#table(type table [{fields}], {{", "M table schema")
                self.assertEqual(query[-1], "})", "M table terminator")
                self.assertEqual(len(query) - 2, len(rows), "Embedded row count")
                for i, row in enumerate(rows, 1):
                    self.assertEqual(len(row), len(header), f"{filename} line {i + 1} width")
                    cells = ['"' + v.replace('"', '""') + '"' if f in dimensions else str(int(v))
                             for f, v in zip(header, row)]
                    literal = "{" + ", ".join(cells) + ("}," if i < len(rows) else "}")
                    self.assertEqual(query[i], literal, f"{name} differs from {filename} line {i + 1}")

    def test_forecast_prices_match_dispatch(self):
        dispatch = PROJECTS / "01-dispatch" / "results"
        forecast = PROJECTS / "16-workload-forecast"
        # Read literal cents without importing either simulation or its dependencies.
        tree = ast.parse((forecast / "run.py").read_text(encoding="utf-8"))
        names = {"Surge": "PEAK_BENEFIT", "Normal": "NORMAL_PENALTY"}
        constants = {target.id: ast.literal_eval(node.value)
                     for node in tree.body if isinstance(node, ast.Assign)
                     for target in node.targets if isinstance(target, ast.Name)
                     and target.id in names.values()}
        daily = {}
        for row in records(dispatch / "days.csv"):
            key = (row["load"], row["policy"], row["day"])
            self.assertNotIn(key, daily, f"Duplicate dispatch observation {key}")
            daily[key] = Decimal(row["cost_usd"])
        for load, name in names.items():
            with self.subTest(load=load):
                base = {d for l, policy, d in daily if l == load and policy == "Current"}
                extra = {d for l, policy, d in daily if l == load and policy == "Extra packer"}
                self.assertTrue(base, f"No dispatch days for {load}")
                self.assertEqual(base, extra, "Unpaired dispatch days")
                saving = sum(daily[load, "Current", d] - daily[load, "Extra packer", d]
                             for d in base) / len(base)
                summary = [Decimal(r["saved_usd"]) for r in records(dispatch / "policies.csv")
                           if r["load"] == load and r["policy"] == "Extra packer"]
                self.assertEqual(summary, [round(saving, 4)], "Case 01 paired mean vs policies.csv")
                signed = saving if load == "Surge" else -saving
                self.assertIs(type(constants.get(name)), int, f"Case 16 needs integer {name} cents")
                self.assertEqual(constants[name], round(signed * 100), f"Case 16 {name} vs case 01")
