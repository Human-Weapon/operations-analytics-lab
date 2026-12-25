"""Create a local Tableau extract from generated ticket rows and verify the saved file."""
import csv
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from tableauhyperapi import Connection, CreateMode, HyperProcess, Inserter, SqlType, TableDefinition, TableName, Telemetry

ROOT = Path(__file__).resolve().parent / "results"
TABLE = TableName("Extract", "Extract")
TYPES = [SqlType.big_int(), SqlType.text(), SqlType.text(), SqlType.timestamp(),
         SqlType.text(), SqlType.text(), SqlType.big_int(), SqlType.double(),
         SqlType.big_int(), SqlType.big_int()]


def convert(values):
    row = list(values)
    row[3] = datetime.fromisoformat(row[3])
    for i in (0, 6, 8, 9):
        row[i] = int(row[i])
    row[7] = float(row[7])
    return row


def export():
    with (ROOT / "tickets.csv").open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        names = next(reader)
        rows = [convert(row) for row in reader]
    definition = TableDefinition(TABLE, [TableDefinition.Column(label, kind)
                                         for label, kind in zip(names, TYPES, strict=True)])
    with TemporaryDirectory(dir=ROOT) as scratch:
        target = Path(scratch) / "service.hyper"
        settings = {"log_config": ""}
        with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters=settings) as hyper:
            with Connection(hyper.endpoint, str(target), CreateMode.CREATE) as conn:
                conn.catalog.create_schema("Extract")
                conn.catalog.create_table(definition)
                with Inserter(conn, definition) as insert:
                    insert.add_rows(rows)
                    insert.execute()
            with Connection(hyper.endpoint, str(target)) as conn:
                totals = conn.execute_list_query(
                    f'SELECT COUNT(*), COUNT(DISTINCT "ticket"), SUM("breach"), SUM("reopened") FROM {TABLE}')
                assert totals[0] == [len(rows), len(rows), sum(r[9] for r in rows), sum(r[8] for r in rows)]
                print("Verified persisted Tableau totals", totals[0])
        target.replace(ROOT / "service.hyper")


if __name__ == "__main__":
    export()
