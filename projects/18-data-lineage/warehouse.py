"""Compile direct dependencies and run safe SQL projections on visible partitions."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3


SCHEMA = {
    "picks": {"job_id": "INTEGER", "sku": "INTEGER", "units": "INTEGER",
              "state": "TEXT", "elapsed_s": "INTEGER", "audit_code": "TEXT"},
    "catalog": {"sku": "INTEGER", "unit_cents": "INTEGER", "fragile": "INTEGER"},
    "labor": {"worker": "INTEGER", "role": "TEXT", "minutes": "INTEGER"},
}
EXPECTED = {"picks": 96, "catalog": 12, "labor": 8}
KEYS = {"picks": "job_id", "catalog": "sku", "labor": "worker"}
DOMAINS = {
    "picks.units": "units BETWEEN 1 AND 100",
    "picks.elapsed_s": "elapsed_s BETWEEN 1 AND 3600",
    "picks.state": "state IN ('void', 'shipped')",
    "catalog.unit_cents": "unit_cents BETWEEN 1 AND 1000000",
    "catalog.fragile": "fragile IN (0, 1)",
    "labor.role": "role IN ('pick', 'pack')",
    "labor.minutes": "minutes BETWEEN 1 AND 60",
}


@dataclass(frozen=True)
class Model:
    name: str
    inputs: tuple
    outputs: dict
    join: str = ""
    predicate: str = ""

    def sql(self, blocked):
        fields = [f"{expr} AS {col}" for col, expr in self.outputs.items()
                  if f"{self.name}.{col}" not in blocked]
        # Preserve row multiplicity for COUNT(*) even if every detail field failed.
        projection = ",\n       ".join(fields) or "1 AS row_present"
        source = (" JOIN " if self.join else " CROSS JOIN ").join(self.inputs)
        on = f" ON {self.join}" if self.join else ""
        where = f"\nWHERE {self.predicate}" if self.predicate else ""
        return (f"CREATE TABLE {self.name} AS\nSELECT {projection}\n"
                f"FROM {source}{on}{where};")


# Topological order. Each predicate and expression is also compiled in isolation.
MODELS = [
    Model("shipped", ("picks",), {"sku": "sku", "units": "units", "elapsed_s": "elapsed_s"},
          predicate="state = 'shipped'"),
    Model("valued", ("shipped", "catalog"),
          {"value_cents": "shipped.units * catalog.unit_cents",
           "fragile_units": "CASE WHEN catalog.fragile = 1 THEN shipped.units ELSE 0 END"},
          join="shipped.sku = catalog.sku"),
    Model("throughput", ("shipped",),
          {"jobs": "COUNT(*)", "units": "COALESCE(SUM(units), 0)",
           "slow_jobs": "COUNT(*) FILTER (WHERE elapsed_s > 180)"}),
    Model("inventory", ("valued",),
          {"value_cents": "COALESCE(SUM(value_cents), 0)",
           "fragile_units": "COALESCE(SUM(fragile_units), 0)"}),
    Model("staffing", ("labor",), {"minutes": "SUM(minutes)"}, predicate="role = 'pick'"),
    Model("productivity", ("throughput", "staffing"),
          {"uph_x100": "throughput.units * 6000 / staffing.minutes"}),
]
TILES = {
    "flow.jobs": "throughput.jobs", "flow.units": "throughput.units",
    "flow.slow_jobs": "throughput.slow_jobs", "stock.value_cents": "inventory.value_cents",
    "stock.fragile_units": "inventory.fragile_units", "labor_board.minutes": "staffing.minutes",
    "labor_board.uph_x100": "productivity.uph_x100",
}


def create_source(db, feed, schema):
    columns = ", ".join(f"{col} {kind}" for col, kind in schema.items())
    db.execute(f"CREATE TABLE {feed} ({columns}) STRICT")


def reads(db, inputs, expression):
    """Ask SQLite which named columns bind to one expression. Never scan data."""
    columns = set()

    def capture(action, relation, column, database, trigger):
        if action == sqlite3.SQLITE_READ and column:
            columns.add(f"{relation}.{column}")
        return sqlite3.SQLITE_OK

    db.set_authorizer(capture)
    try:
        db.execute(f"EXPLAIN SELECT {expression} FROM {' CROSS JOIN '.join(inputs)}")
    finally:
        db.set_authorizer(None)
    return sorted(columns)


def compile_graph():
    """Emit edges in topological order. @rows denotes the input row set, including repeats."""
    edges = []
    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        for feed, schema in SCHEMA.items():
            create_source(db, feed, schema)
        available = set()
        for model in MODELS:
            rows = f"{model.name}.@rows"
            for parent in model.inputs:
                edges.append((f"{parent}.@rows", rows, "row set"))
            for kind, expression in [("filter", model.predicate), ("join", model.join)]:
                if expression:
                    edges.extend((col, rows, kind) for col in reads(db, model.inputs, expression))
            for field, expression in model.outputs.items():
                out = f"{model.name}.{field}"
                available.add(out)
                edges.append((rows, out, "row set"))
                edges.extend((col, out, "expression") for col in reads(db, model.inputs, expression))
            db.execute(model.sql(set()))
        assert set(TILES.values()) <= available
        edges.extend((source, tile, "dashboard") for tile, source in TILES.items())
    return edges


def propagate(edges, failures):
    """Keep every failed ancestor, including overlapping causes of a held KPI."""
    roots = {node: {node} for node in failures}
    for parent, child, _ in edges:
        if parent in roots:
            roots.setdefault(child, set()).update(roots[parent])
    return roots


def load(db, visible):
    for f, batch in visible.items():
        create_source(db, f, batch.schema)
        params = ", ".join("?" for _ in batch.schema)
        db.executemany(f"INSERT INTO {f} VALUES ({params})",
                       [tuple(row[k] for k in batch.schema) for row in batch.rows])


def contracts(db, visible):
    errors = {}

    def scalar(sql):
        return db.execute(sql).fetchone()[0]

    for feed, required in SCHEMA.items():
        rows = f"{feed}.@rows"
        if feed not in visible:
            errors[rows] = "no current partition"
            continue
        if scalar(f"SELECT COUNT(*) FROM {feed}") != EXPECTED[feed]:
            errors[rows] = "row count"
            continue
        schema = {r[1]: r[2] for r in db.execute(f"PRAGMA table_info({feed})")}
        for col, dtype in required.items():
            field = f"{feed}.{col}"
            # The grain of each fact table depends on the identity key.
            target = rows if col in ("job_id", "worker") else field
            if schema.get(col) != dtype:
                errors[target] = "missing column" if col not in schema else "type mismatch"
            elif scalar(f"SELECT COUNT(*) FROM {feed} WHERE {col} IS NULL"):
                errors[target] = "null"
            elif col == KEYS[feed] and scalar(f"SELECT COUNT(DISTINCT {col}) FROM {feed}") != EXPECTED[feed]:
                errors[target] = "duplicate key"
            elif field in DOMAINS and scalar(f"SELECT COUNT(*) FROM {feed} WHERE NOT ({DOMAINS[field]})"):
                errors[field] = "out of domain"
    if not errors.keys() & {"picks.@rows", "picks.sku", "catalog.@rows", "catalog.sku"}:
        if scalar("SELECT COUNT(*) FROM picks LEFT JOIN catalog USING (sku) WHERE catalog.sku IS NULL"):
            errors["picks.sku"] = "orphan key"
    if not errors.keys() & {"labor.@rows", "labor.role"}:
        if not scalar("SELECT COUNT(*) FROM labor WHERE role = 'pick'"):
            errors["labor.role"] = "no pick workers"
    return errors


def materialize(db, blocked):
    for model in MODELS:
        if f"{model.name}.@rows" not in blocked:
            db.execute(model.sql(blocked))
    values = {}
    for tile, field in TILES.items():
        if tile not in blocked:
            table, col = field.split(".")
            [(value,)] = db.execute(f"SELECT {col} FROM {table}")
            assert type(value) is int
            values[tile] = value
    return values


def evaluate(hour, minute, events, graph):
    visible = {}
    for e in events:
        if e.hour == hour and e.minute <= minute:
            if e.feed not in visible or e.minute > visible[e.feed].minute:
                visible[e.feed] = e
    with closing(sqlite3.connect(":memory:")) as db:
        load(db, visible)
        errors = contracts(db, visible)
        blocked = propagate(graph, errors)
        values = materialize(db, blocked)
    return visible, errors, blocked, values
