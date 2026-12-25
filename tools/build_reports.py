"""Generate self-contained PBIP projects from the audited CSV snapshots."""
import csv
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

BASE = Path(__file__).resolve().parents[1] / "projects"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
CASH = "$#,0.00;($#,0.00);$0.00"
COUNT = "#,0"
RATE = "0.00%;(0.00%);0.00%"
POINTS = '0.00" pp";(0.00" pp");0.00" pp"'


def write(file, content, schema=None):
    file.parent.mkdir(parents=True, exist_ok=True)
    if schema:
        content = {"$schema": SCHEMA + schema + "/schema.json", **content}
    file.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inline_source(source, text_fields):
    with source.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        rows = list(reader)
    # Convert every non-text source to integer before constructing the M table.
    def literal(name, value):
        if name in text_fields:
            assert value.replace(" ", "").isalnum()
            return '"' + value + '"'
        return str(int(value))
    fields = ", ".join(f"{n} = " + ("text" if n in text_fields else "Int64.Type") for n in headers)
    values = ["{" + ", ".join(literal(n, row[n]) for n in headers) + "}" for row in rows]
    query = "#table(type table [" + fields + "], {\n" + ",\n".join(values) + "\n})"
    return headers, query


def semantic_model(folder, table, source, dimensions, calculations):
    fields, query = inline_source(source, dimensions)
    model = {"name": table, "id": str(uuid5(NAMESPACE_URL, "simulated-operations/" + table)),
             "compatibilityLevel": 1601, "model": {
                 "culture": "en-US", "sourceQueryCulture": "en-US",
                 "defaultPowerBIDataSourceVersion": "powerBI_V3",
                 "tables": [{"name": table,
                     "columns": [{"name": col, "sourceColumn": col, "summarizeBy": "none",
                                  "dataType": "string" if col in dimensions else "int64"}
                                 for col in fields],
                     "partitions": [{"name": table, "mode": "import",
                                     "source": {"type": "m", "expression": query.splitlines()}}],
                     "measures": [{"name": name, "expression": expr, "formatString": fmt}
                                  for name, (expr, fmt) in calculations.items()]}]}}
    write(folder / "model.bim", model)
    write(folder / "definition.pbism", {"version": "4.2", "settings": {"qnaEnabled": False}},
          "item/semanticModel/definitionProperties/1.0.0")
    return set(fields)


def report(folder, table, csv_name, dimensions, calculations, title, subtitle, charts, details):
    root = BASE / folder / "powerbi"
    report_path = root / (table + ".Report")
    model_path = root / (table + ".SemanticModel")
    fields = semantic_model(model_path, table, BASE / folder / "results" / csv_name, dimensions, calculations)
    write(root / (table + ".pbip"), {"version": "1.0",
          "artifacts": [{"report": {"path": report_path.name}}], "settings": {"enableAutoRecovery": True}},
          "pbip/pbipProperties/1.0.0")
    write(report_path / "definition.pbir",
          {"version": "4.0", "datasetReference": {"byPath": {"path": "../" + model_path.name}}},
          "item/report/definitionProperties/2.0.0")
    page = report_path / "definition" / "pages" / "Overview"
    write(page.parent.parent / "version.json", {"version": "2.0.0"}, "item/report/definition/versionMetadata/1.0.0")
    write(page.parent.parent / "report.json", {"themeCollection": {}}, "item/report/definition/report/3.0.0")
    write(page.parent / "pages.json", {"pageOrder": ["Overview"], "activePageName": "Overview"},
          "item/report/definition/pagesMetadata/1.0.0")
    write(page / "page.json", {"name": "Overview", "displayName": title, "displayOption": "FitToPage",
                               "height": 860, "width": 1320}, "item/report/definition/page/2.0.0")

    def field(label):
        assert label in calculations or label in fields
        kind = "Measure" if label in calculations else "Column"
        return {"field": {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": label}},
                "queryRef": f"{table}.{label}", "nativeQueryRef": label}

    def add(kind, bounds, values=None, heading="", options=None):
        left, top, width, height = bounds
        name = uuid5(NAMESPACE_URL, f"{table}/{kind}/{left}/{top}").hex[:20]
        visual = {"visualType": kind}
        if values:
            visual["query"] = {"queryState": {k: {"projections": [field(v) for v in labels]}
                                              for k, labels in values.items()}}
            visual["drillFilterOtherVisuals"] = True
        if heading:
            visual["visualContainerObjects"] = {"title": [{"properties": {
                "show": {"expr": {"Literal": {"Value": "true"}}},
                "text": {"expr": {"Literal": {"Value": "'" + heading + "'"}}}}}]}
        if options:
            visual["objects"] = options
        pos = {"x": left, "y": top, "width": width, "height": height, "z": top * 1500 + left,
               "tabOrder": top * 1500 + left}
        write(page / "visuals" / name / "visual.json", {"name": name, "position": pos, "visual": visual},
              "item/report/definition/visualContainer/2.9.0")

    def paragraph(text, size, color):
        return {"textRuns": [{"value": text, "textStyle": {"fontFamily": "Segoe UI",
                "fontSize": size, "color": color}}], "horizontalTextAlignment": "left"}

    add("textbox", (20, 12, 1280, 85), options={"general": [{"properties": {"paragraphs": [
        paragraph(title, "28px", "#152D42"), paragraph(subtitle, "15px", "#385169")]}}]})
    add("cardVisual", (22, 104, 1276, 115), {"Data": list(calculations)[:3]})
    for k, (group, measures, heading) in enumerate(charts):
        add("clusteredBarChart", (22 + k * 646, 238, 628, 280), {"Category": [group], "Y": measures}, heading)
    add("tableEx", (22, 536, 1276, 298), {"Values": details}, "Select a bar to filter the detail")


if __name__ == "__main__":
    report("02-stock-ledger", "Inventory", "reconciliation.csv", ["sku", "site", "family", "action"], {
        "Positions": ("COUNTROWS('Inventory')", COUNT),
        "Recount lines": ("COALESCE(CALCULATE([Positions], KEEPFILTERS('Inventory'[action] = \"Recount\")),0)", COUNT),
        "Gross exposure": ("DIVIDE(SUM('Inventory'[exposure_cents]),100)", CASH),
        "Counted units": ("SUM('Inventory'[counted])", COUNT),
        "Book units": ("SUM('Inventory'[final_book])", COUNT),
        "Difference": ("[Counted units] - [Book units]", COUNT)},
        "Cycle count exceptions", "Simulated inventory  /  Day 60  /  All effective movements posted  /  USD",
        [("site", ["Gross exposure"], "Gross exposure by site"),
         ("action", ["Positions"], "Posting and count disposition")],
        ["site", "sku", "family", "action", "Counted units", "Book units", "Difference", "Gross exposure"])
    cols = {"Q1 contribution": "Q1", "Q2 contribution": "Q2", "Net impact": "Change",
            "Volume effect": "Volume", "Mix effect": "Mix", "Price effect": "Price",
            "Cost effect": "Cost", "Return effect": "Returns"}
    report("11-margin-bridge", "Contribution", "bridge_cents.csv", ["sku", "family"],
           {k: (f"DIVIDE(SUM('Contribution'[{v}]),100)", CASH) for k, v in cols.items()},
           "Quarterly contribution bridge", "Simulated distribution business  /  Select a family to inspect its SKU effects  /  USD",
           [("family", ["Net impact"], "Net change by family"),
            ("family", list(cols)[3:], "Components of change")], ["family", "sku", *list(cols)[2:]])
    changes = ["Within effect", "Mix effect", "Observed change"]
    report("17-service-mix", "Delivery", "service_mix.csv", ["site", "route"], {
        "P1 on time": ("DIVIDE(SUM('Delivery'[on_time_p1]), SUM('Delivery'[dispatches_p1]))", RATE),
        "P2 on time": ("DIVIDE(SUM('Delivery'[on_time_p2]), SUM('Delivery'[dispatches_p2]))", RATE),
        "P2 at P1 mix": (
            "VAR HasSupport = ISEMPTY(FILTER('Delivery', 'Delivery'[dispatches_p1] <= 0 || "
            "'Delivery'[dispatches_p2] <= 0 || ISBLANK('Delivery'[on_time_p1]) || "
            "ISBLANK('Delivery'[on_time_p2]))) "
            "VAR ExpectedCount = SUMX('Delivery', 'Delivery'[dispatches_p1] * "
            "DIVIDE('Delivery'[on_time_p2], 'Delivery'[dispatches_p2])) "
            "RETURN IF(HasSupport, IF(COUNTROWS('Delivery') = 1, [P2 on time], "
            "DIVIDE(ExpectedCount, SUM('Delivery'[dispatches_p1]))))", RATE),
        changes[0]: ("IF(NOT ISBLANK([P2 at P1 mix]), 100 * ([P2 at P1 mix] - [P1 on time]))", POINTS),
        changes[1]: ("IF(NOT ISBLANK([P2 at P1 mix]), 100 * ([P2 on time] - [P2 at P1 mix]))", POINTS),
        changes[2]: ("IF(NOT ISBLANK([P1 on time]) && NOT ISBLANK([P2 on time]), "
                     "100 * ([P2 on time] - [P1 on time]))", POINTS),
        "P1 volume": ("SUM('Delivery'[dispatches_p1])", COUNT),
        "P2 volume": ("SUM('Delivery'[dispatches_p2])", COUNT)},
        "On-time delivery and route mix", "Synthetic dispatches  /  P1 weights within selection  /  Changes in percentage points",
        [("site", changes, "Change by depot (pp)"), ("route", ["P1 volume", "P2 volume"], "Dispatches by route")],
        ["site", "route", "P1 volume", "P2 volume", "P1 on time", "P2 on time", *changes])
