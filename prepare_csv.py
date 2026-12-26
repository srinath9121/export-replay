"""Prepare explicitly mapped CSV exports for a local, one-row-per-ID comparison."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from export_replay_app import MAX_COMPARE_FILE, MAX_COMPARE_ROWS, MAX_PREVIEW_ROWS, compare_files

PREVIEW_LIMIT = 10


def prepare(text, name, id_column, date_column=None, amount_column=None,
            *, trim=False, uppercase=False, prefix=None, scope_column=None):
    """Map headers, keep original line spans, and detect normalization collisions."""
    if len(text.encode("utf-8")) > MAX_COMPARE_FILE:
        raise ValueError(f"{name}: exceeds the comparison file size limit.")
    if (date_column is None) != (amount_column is None):
        raise ValueError("Date and amount columns must be mapped together.")
    columns = [id_column] if date_column is None else [id_column, date_column, amount_column]
    mapped_columns = columns + ([scope_column] if scope_column is not None else [])
    if not all(mapped_columns) or len(set(mapped_columns)) != len(mapped_columns):
        raise ValueError(f"{name}: map each field to a different, non-empty column.")
    if prefix == "":
        raise ValueError("The agreed ID prefix cannot be empty.")
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    canonical = ["order_id"] if date_column is None else [
        "order_id", "order_date", "order_total_inr"
    ]
    writer.writerow(canonical)
    records = {}
    changed = []
    changed_count = 0
    row_count = 0
    try:
        header = next(reader, [])
        for column in mapped_columns:
            if header.count(column) != 1:
                raise ValueError(f"{name}: expected exactly one column named {column!r}.")
        indices = [header.index(column) for column in columns]
        scope_index = header.index(scope_column) if scope_column is not None else None
        while True:
            start = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"{name}, line {start}: inconsistent column count.")
            raw_id = row[indices[0]]
            key = raw_id.strip() if trim else raw_id
            if prefix is not None:
                if not key.startswith(prefix):
                    raise ValueError(f"{name}, line {start}: ID lacks the agreed prefix.")
                key = key[len(prefix):]
            if uppercase:
                key = key.upper()
            if not key.strip() or "\0" in key or len(key) > 256 or len(raw_id) > 256:
                raise ValueError(f"{name}, line {start}: blank or invalid ID.")
            evidence = {"original_id": raw_id, "start": start, "end": reader.line_num}
            mapped_id = key
            if scope_index is not None:
                scope = row[scope_index]
                if not scope.strip() or "\0" in scope:
                    raise ValueError(f"{name}, line {start}: blank or invalid scope ID.")
                evidence["scope_id"] = scope
                # Encode the two components without separator ambiguity.
                key = json.dumps([scope, mapped_id], ensure_ascii=False, separators=(",", ":"))
                if len(key) > 256:
                    raise ValueError(f"{name}, line {start}: composite ID exceeds 256 characters.")
            records.setdefault(key, []).append(evidence)
            if mapped_id != raw_id:
                changed_count += 1
                if len(changed) < PREVIEW_LIMIT:
                    changed.append({**evidence, "mapped_id": mapped_id})
            writer.writerow([key] + [row[index] for index in indices[1:]])
            row_count += 1
            if row_count > MAX_COMPARE_ROWS:
                raise ValueError(f"{name}: exceeds the {MAX_COMPARE_ROWS:,} row limit.")
    except csv.Error as error:
        raise ValueError(f"{name}: invalid CSV near line {reader.line_num}.") from error

    # Identical repeated IDs remain duplicates for the original comparison.
    # Distinct original IDs collapsing to one key are unsafe to compare.
    collisions = []
    for key, rows in records.items():
        originals = {}
        for row in rows:
            originals.setdefault(row["original_id"], row)
        if len(originals) > 1:
            finding = {
                "mapped_id": key, "distinct_original_ids": len(originals),
                "examples": list(originals.values())[:PREVIEW_LIMIT],
            }
            if scope_column is not None:
                finding["scope_id"], finding["mapped_id"] = json.loads(key)
            collisions.append(finding)
    normalized = output.getvalue()
    if len(normalized.encode("utf-8")) > MAX_COMPARE_FILE:
        raise ValueError(f"{name}: prepared CSV exceeds the comparison file size limit.")
    column_mapping = dict(zip(canonical, columns))
    if scope_column is not None:
        column_mapping["scope_id"] = scope_column
    return {
        "payload": {"name": name, "column": "order_id", "text": normalized},
        "records": records,
        "preview": {"file": name, "rows": row_count,
                    "column_mapping": column_mapping,
                    "changed_ids": changed_count, "changes": changed,
                    "collision_count": len(collisions), "collisions": collisions[:PREVIEW_LIMIT]},
    }


def compare_prepared(source, report, amounts=False):
    """Reuse the SQLite engine, but report original rather than prepared row references."""
    scoped = ["scope_id" in file["preview"]["column_mapping"] for file in (source, report)]
    if scoped[0] != scoped[1]:
        raise ValueError("Map a scope column in both files or neither.")
    if any(file["preview"]["collision_count"] for file in (source, report)):
        raise ValueError("Normalization collisions must be resolved before comparing.")
    result = compare_files({"source": source["payload"], "report": report["payload"],
                            "compare_amounts": amounts})
    result.pop("findings_csv")  # Its line numbers refer to the prepared CSV, not the inputs.
    for finding in result["findings"]:
        key = finding["id"]
        evidence = []
        for role, file in (("Source", source), ("Report", report)):
            rows = file["records"].get(key, [])
            evidence.append({"role": role, "file_name": file["payload"]["name"],
                             "row_count": len(rows), "rows": rows[:MAX_PREVIEW_ROWS]})
        finding["evidence"] = evidence
        if scoped[0]:
            finding["scope_id"], finding["id"] = json.loads(key)
        finding.pop("lines")  # Original spans are provided by role in evidence instead.
    return result


def read_text(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_COMPARE_FILE + 1)
    if len(raw) > MAX_COMPARE_FILE:
        raise ValueError(f"{path.name}: exceeds the comparison file size limit.")
    return raw.decode("utf-8-sig")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    for role in ("source", "report"):
        parser.add_argument(f"--{role}-id", default="order_id", help="Exact ID column heading")
        parser.add_argument(f"--{role}-scope", help="Exact branch or supplier ID heading")
        parser.add_argument(f"--{role}-date", help="Exact order date heading")
        parser.add_argument(f"--{role}-amount", help="Exact comparable INR total heading")
        parser.add_argument(f"--{role}-prefix", help="Remove this exact, required ID prefix")
    parser.add_argument("--trim-ids", action="store_true", help="Explicitly trim ID whitespace")
    parser.add_argument("--uppercase-ids", action="store_true", help="Explicitly uppercase IDs")
    parser.add_argument("--compare", action="store_true", help="Compare after reviewing preview")
    args = parser.parse_args(argv)
    if (args.source_scope is None) != (args.report_scope is None):
        parser.error("Map a scope column in both files or neither.")
    amounts = (args.source_date, args.source_amount, args.report_date, args.report_amount)
    if any(value is not None for value in amounts) and not all(amounts):
        parser.error("Map dates and INR totals in both files, or omit all four mappings.")
    try:
        files = [
            prepare(read_text(path), path.name, id_col, date_col, amount_col,
                    trim=args.trim_ids, uppercase=args.uppercase_ids, prefix=prefix,
                    scope_column=scope)
            for path, id_col, date_col, amount_col, prefix, scope in (
                (args.source, args.source_id, args.source_date, args.source_amount,
                 args.source_prefix, args.source_scope),
                (args.report, args.report_id, args.report_date, args.report_amount,
                 args.report_prefix, args.report_scope),
            )
        ]
        preview = {role: file["preview"] for role, file in zip(("source", "report"), files)}
        report = {"preview": preview, "comparison": None}
        if any(file["preview"]["collision_count"] for file in files):
            report["status"] = "blocked: normalization collisions"
            code = 2
        elif args.compare:
            result = compare_prepared(*files, amounts=all(amounts))
            report["comparison"] = result
            report["status"] = "findings" if result["finding_count"] else "no findings"
            code = 1 if result["finding_count"] else 0
        else:
            report["status"] = "preview only; no comparison performed"
            code = 0
        print(json.dumps(report, indent=2, ensure_ascii=True))
        return code
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Cannot prepare exports: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
