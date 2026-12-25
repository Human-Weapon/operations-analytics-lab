"""Replay the release gates, then score them against independent synthetic truth."""
from contextlib import closing
import csv
from dataclasses import replace
from math import ceil
from pathlib import Path
import sqlite3

from fixtures import CHECKS, HOURS, INCIDENTS, edit_first, generate, reference, shipments
from warehouse import MODELS, SCHEMA, TILES, compile_graph, evaluate, load, materialize, propagate


OUT = Path(__file__).resolve().parent / "results"
POLICIES = ("blanket", "lineage")


def write(filename, header, rows):
    with (OUT / filename).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def joined(items):
    return "|".join(sorted(items))


def probe(clean, edges):
    """Observe sensitive KPIs with a second implementation and deliberate graph omissions."""
    changes = {
        "picks.job_id": 999, "picks.sku": 2, "picks.units": 9, "picks.state": "void",
        "picks.elapsed_s": 30, "picks.audit_code": "checked",
        "catalog.sku": 999, "catalog.unit_cents": 780, "catalog.fragile": 0,
        "labor.worker": 999, "labor.role": "pack", "labor.minutes": 15,
    }
    assert set(changes) == {f"{f}.{c}" for f, schema in SCHEMA.items() for c in schema}
    changes.update({f"{f}.@rows": None for f in SCHEMA})
    observed = {}
    rows = []
    for root, new in changes.items():
        feed, column = root.split(".")
        batch = clean[feed]
        altered = (replace(batch, rows=batch.rows[1:]) if column == "@rows"
                   else edit_first(batch, **{column: new}))
        changed = clean | {feed: altered}
        before, after = reference(clean), reference(changed)
        # Probe bad inputs without quarantine to see what could have escaped.
        with closing(sqlite3.connect(":memory:")) as db:
            load(db, changed)
            assert materialize(db, {}) == after
        affected = {k for k in before if before[k] != after[k]}
        observed[root] = affected
        predicted = TILES.keys() & propagate(edges, [root]).keys()
        assert affected == predicted, (root, affected ^ predicted)
        misses = []
        for omission in ("filter", "join"):
            damaged = [e for e in edges if e[2] != omission]
            misses.append(len(affected - propagate(damaged, [root]).keys()))
        rows.append((root, "drop first row" if new is None else new, joined(affected),
                     joined(predicted), len(affected - predicted), *misses))
    assert sum(r[-2] for r in rows) == 8 and sum(r[-1] for r in rows) == 4
    write("sensitivity.csv", "source replacement observed_tiles predicted_tiles missed "
          "missed_without_filters missed_without_joins", rows)
    return observed


def test_missing_inputs(clean, graph, observed):
    """A deleted column must never be bound by a surviving query."""
    truth = reference(clean)
    for source in observed:
        feed, column = source.split(".")
        surviving = dict(clean)
        if column == "@rows":
            del surviving[feed]
        else:
            batch = clean[feed]
            schema = {k: v for k, v in batch.schema.items() if k != column}
            surviving[feed] = replace(batch, schema=schema,
                                      rows=[{k: row[k] for k in schema} for row in batch.rows])
        # An absent identity key prevents verification of fact grain.
        root = f"{feed}.@rows" if column in ("job_id", "worker") else source
        _, errors, _, published = evaluate(HOURS.start, CHECKS[0], surviving.values(), graph)
        assert errors.keys() == {root}
        assert published == {k: v for k, v in truth.items() if k not in observed[root]}


def replay(events, graph):
    """Choose releases with no access to incident labels, recovery schedule or oracle."""
    cache = {policy: {} for policy in POLICIES}
    ledger, checks = [], []
    for h in HOURS:
        for m in CHECKS:
            state = evaluate(h, m, events, graph)
            visible, errors, blocked, current = state
            checks.append((h, m, visible, errors))
            for policy in POLICIES:
                for tile in TILES:
                    reasons = errors if policy == "blanket" else blocked.get(tile, set())
                    if not reasons:
                        cache[policy][tile] = h, current[tile]
                    served, value = cache[policy][tile]  # The first partition is healthy.
                    age = (h - served) * 60 + m
                    ledger.append((h, m, policy, tile, joined(reasons), served, value, age))
            # Reorder the prefix and physically discard all future deliveries.
            prefix = [e for e in reversed(events) if (e.hour, e.minute) <= (h, m)]
            assert evaluate(h, m, prefix, graph) == state
    return checks, ledger


def expected_errors(h, m):
    # Specified independently from the SQL checks and evaluated only after replay.
    causes = {
        "renamed price": "catalog.unit_cents", "invalid state": "picks.state",
        "duplicate key": "catalog.sku", "orphan SKU": "picks.sku",
        "duration as text": "picks.elapsed_s", "short extract": "picks.@rows",
        "negative minutes": "labor.minutes", "negative units": "picks.units",
        "null audit tag": "picks.audit_code",
    }
    return {f"{f}.@rows" if fault == "late" else causes[fault]
            for (hour, f), (fault, repair) in INCIDENTS.items() if hour == h and m < repair}


def audit(clean, events, checks, ledger, observed):
    truth = {h: reference(feeds) for h, feeds in clean.items()}
    evidence, summary = [], []
    for h, m, visible, errors in checks:
        assert errors.keys() == expected_errors(h, m)
        for feed in SCHEMA:
            batch = visible.get(feed)
            if batch:
                assert batch.hour == h and batch.minute <= m
            failed = {k: v for k, v in errors.items() if k.startswith(feed + ".")}
            evidence.append((h, m, feed, batch.minute if batch else "",
                             len(batch.rows) if batch else "", joined(failed), joined(failed.values())))
    for policy in POLICIES:
        n = first = unnecessary = unsafe = 0
        ages = []
        for h, m, rule, tile, reason, served, value, age in ledger:
            if rule != policy:
                continue
            errors = expected_errors(h, m)
            affected = {root for root in errors if tile in observed[root]}
            assert reason == joined(errors if policy == "blanket" else affected)
            assert served == h - int(bool(reason))
            assert value == truth[served][tile]
            assert age == 60 * (h - served) + m
            assert m != CHECKS[-1] or served == h
            unsafe += bool(affected) and served == h
            unnecessary += not affected and served < h
            first += m == CHECKS[0] and served == h
            n += served == h
            ages.append(age)
        total = len(ages)
        assert total == len(HOURS) * len(CHECKS) * len(TILES)
        assert unsafe == 0 and sum(a <= 60 for a in ages) == n
        assert policy == "blanket" or unnecessary == 0
        summary.append((policy, total, n, total - n, unnecessary, unsafe, first,
                        len(HOURS) * len(TILES), round(sum(ages) / total, 2),
                        sorted(ages)[ceil(0.95 * total) - 1]))
    assert summary[1][2] - summary[0][2] == summary[0][4]
    write("policies.csv", "policy checks current held unnecessary_holds unsafe_releases "
          "current_at_first_check first_checks mean_age_min p95_age_min", summary)
    write("deliveries.csv", "end_hour arrival_min feed rows schema",
          [(e.hour, e.minute, e.feed, len(e.rows), joined(f"{k} {v}" for k, v in e.schema.items()))
           for e in events])
    write("contracts.csv", "end_hour check_min feed latest_arrival_min rows failed_fields issues", evidence)
    write("decisions.csv", "end_hour check_min policy tile held_by served_hour value age_min", ledger)
    write("truth.csv", "end_hour " + " ".join(TILES),
          [(h, *(values[k] for k in TILES)) for h, values in truth.items()])
    incidents = []
    for (h, feed), (fault, repair) in INCIDENTS.items():
        root, = [r for r in expected_errors(h, CHECKS[0]) if r.startswith(feed + ".")]
        verified = next(m for hour, m, _, errors in checks if hour == h and root not in errors)
        assert verified == next(m for m in CHECKS if m >= repair)
        incidents.append((h, feed, fault, root, joined(observed[root]), repair, verified))
    write("incidents.csv", "end_hour feed fault root affected_tiles clean_arrival_min verified_min",
          incidents)
    return summary


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable all verification steps")
    OUT.mkdir(exist_ok=True)
    clean = generate()
    events = shipments(clean)
    graph = compile_graph()
    checks, ledger = replay(events, graph)
    observed = probe(clean[HOURS.start], graph)
    test_missing_inputs(clean[HOURS.start], graph, observed)
    summary = audit(clean, events, checks, ledger, observed)
    write("lineage.csv", "upstream downstream dependency", graph)
    (OUT / "build.sql").write_text("-- Full refresh on one healthy hourly input set.\n\n"
                                  + "\n\n".join(model.sql(set()) for model in MODELS) + "\n",
                                  encoding="utf-8")
    print((OUT / "policies.csv").read_text(encoding="utf-8"))
    from chart import draw
    draw(OUT / "decision.png", ledger, summary)


if __name__ == "__main__":
    main()
