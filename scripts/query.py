#!/usr/bin/env python3
"""
query.py — run Cypher against the projected graph.

    python3 scripts/query.py "MATCH (c:Claim) RETURN c.text LIMIT 5"
    python3 scripts/query.py -f queries/coverage-gaps.cypher
    python3 scripts/query.py --json "MATCH (n:Account) RETURN n.id, n.confidence"

--json emits JSONL, which is what the synthesizer droid consumes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cypher", nargs="?")
    ap.add_argument("-f", "--file", type=Path, help="read query from file")
    ap.add_argument("--db", type=Path, default=Path("graph/opsgraph.kz"))
    ap.add_argument("--json", action="store_true", help="emit JSONL")
    args = ap.parse_args()

    query = args.file.read_text(encoding="utf-8") if args.file else args.cypher
    if not query:
        ap.error("provide a query or -f FILE")

    try:
        import kuzu
    except ImportError:
        return int(bool(sys.stderr.write(
            "kuzu not installed. pip install kuzu, then rerun project_graph.py\n")))

    if not args.db.exists():
        return int(bool(sys.stderr.write(
            f"{args.db} not found. Run scripts/project_graph.py first.\n")))

    conn = kuzu.Connection(kuzu.Database(str(args.db), read_only=True))
    result = conn.execute(query)
    cols = result.get_column_names()

    if args.json:
        while result.has_next():
            print(json.dumps(dict(zip(cols, result.get_next())), default=str))
        return 0

    rows = []
    while result.has_next():
        rows.append([str(v) if v is not None else "" for v in result.get_next()])
    if not rows:
        print("(no rows)")
        return 0

    widths = [max(len(c), *(len(r[i]) for r in rows)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(widths[i]) for i, c in enumerate(cols)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(r[i].ljust(widths[i]) for i in range(len(cols))))
    print(f"\n{len(rows)} row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
