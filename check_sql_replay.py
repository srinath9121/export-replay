"""Run a fictional SQL report through Export Replay before publishing."""
import argparse
from contextlib import closing
import csv
import io
import sqlite3

from export_replay_app import compare_files

SOURCE = ((101, 500), (102, 525), (103, 525))
BROKEN_JOIN = "SELECT p.id, p.amount FROM payments p JOIN labels l ON l.payment_id = p.id"
FIXED_JOIN = "SELECT p.id, p.amount FROM payments p LEFT JOIN (SELECT DISTINCT payment_id FROM labels) l ON l.payment_id = p.id"


def export(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("order_id", "order_date", "order_total_inr"))
    writer.writerows((key, "2026-01-01", f"{rupees}.00") for key, rupees in rows)
    return stream.getvalue()


def run(mode):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE payments (id INTEGER PRIMARY KEY, amount INTEGER NOT NULL);
            CREATE TABLE labels (payment_id INTEGER NOT NULL, label TEXT NOT NULL);
            INSERT INTO labels VALUES (101, 'first'), (102, 'first'), (102, 'second');
        """)
        db.executemany("INSERT INTO payments VALUES (?, ?)", SOURCE)
        query = BROKEN_JOIN if mode == "broken" else FIXED_JOIN
        direction = "DESC" if mode == "reordered" else "ASC"
        rows = db.execute(f"{query} ORDER BY p.id {direction}").fetchall()

    result = compare_files({
        "source": {"name": "baseline.csv", "column": "order_id", "text": export(SOURCE)},
        "report": {"name": "candidate.csv", "column": "order_id", "text": export(rows)},
        "compare_amounts": True,
    })
    return rows, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("broken", "fixed", "reordered"))
    mode = parser.parse_args().mode
    rows, result = run(mode)
    print(f"Baseline: {len(SOURCE)} rows | INR {sum(amount for _, amount in SOURCE):,}")
    print(f"Candidate: {len(rows)} rows | INR {sum(amount for _, amount in rows):,}")
    for finding in result["findings"]:
        print(f'{finding["kind"]}: payment {finding["id"]}')
    if result["finding_count"]:
        print("FAIL: the report changed.")
        return 1
    print("PASS: the same payments and amounts are present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
