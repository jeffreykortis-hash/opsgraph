#!/usr/bin/env python3
"""
new_claim.py — append one correctly-formatted claim to a wiki page.

Writes the exact syntax documented in docs/graph-schema.md: a `^c-xxxxxx`
block ref plus an HTML provenance comment, byte-for-byte, so
scripts/project_graph.py parses it without modification. Refuses to write a
claim whose --source file does not exist on disk — an unverifiable
provenance comment is worse than no helper at all. Makes no other edit to
the page: no frontmatter touch, no reordering of existing content.

Usage:
    python3 scripts/new_claim.py \\
      --page wiki/products/databricks-aibi.md \\
      --text "Databricks AI/BI has no write-back to the warehouse." \\
      --source raw/gong/2026-07-22__acme-tech-eval__8f2a1b.md \\
      --span L142-L149 \\
      --confidence high \\
      --about product:databricks-aibi
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import project_graph as pg  # noqa: E402  (reuse the canonical regexes, don't fork them)

SPAN_RE = re.compile(r"^L\d+(-L\d+)?$")
CLAIM_ID_RE = re.compile(r"\^(c-[0-9a-f]{6})\b")
HEX = "0123456789abcdef"


def existing_claim_ids(page: Path) -> set[str]:
    ids: set[str] = set()

    def scan(text: str) -> None:
        ids.update(CLAIM_ID_RE.findall(text))

    if page.exists():
        scan(page.read_text(encoding="utf-8", errors="replace"))

    # Ideally check the whole wiki/ tree, not just the target page, so two
    # different pages authored in the same run can't collide either.
    for ancestor in page.resolve().parents:
        if ancestor.name == "wiki":
            for path in ancestor.rglob("*.md"):
                scan(path.read_text(encoding="utf-8", errors="replace"))
            break

    return ids


def new_claim_id(taken: set[str]) -> str:
    import secrets

    while True:
        cid = "c-" + "".join(secrets.choice(HEX) for _ in range(6))
        if cid not in taken:
            return cid


def build_claim_block(text: str, cid: str, source: str, span: str, confidence: str, about: str | None) -> str:
    comment = f"<!-- src: {source}#{span} conf:{confidence}"
    if about:
        comment += f" about:{about}"
    comment += " -->"
    return f"- {text} ^{cid}\n  {comment}\n"


def insert_claims_section(text: str, block: str) -> str:
    if not text.endswith("\n"):
        text += "\n"
    if not text.endswith("\n\n"):
        text += "\n"
    return text + "## Claims\n\n" + block


def append_to_claims_section(text: str, block: str) -> str:
    m = pg.CLAIMS_SECTION.search(text)
    assert m is not None
    rest = text[m.end():]
    nxt = pg.NEXT_H2.search(rest)
    insert_at = m.end() + (nxt.start() if nxt else len(rest))

    before = text[:insert_at]
    after = text[insert_at:]
    if not before.endswith("\n\n"):
        before = before.rstrip("\n") + "\n\n"
    return before + block + after


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--text", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--span", required=True)
    ap.add_argument("--confidence", required=True, choices=["low", "medium", "high"])
    ap.add_argument("--about", default=None)
    args = ap.parse_args()

    if not SPAN_RE.match(args.span):
        sys.exit(f"invalid --span {args.span!r}: must match {SPAN_RE.pattern}")

    source_path = Path(args.source)
    if not source_path.exists():
        sys.exit(f"--source {args.source} does not exist on disk; refusing to write an unverifiable claim")

    if not args.page.exists():
        sys.exit(f"--page {args.page} does not exist")

    taken = existing_claim_ids(args.page)
    cid = new_claim_id(taken)
    block = build_claim_block(args.text, cid, args.source, args.span, args.confidence, args.about)

    text = args.page.read_text(encoding="utf-8")
    if pg.CLAIMS_SECTION.search(text):
        new_text = append_to_claims_section(text, block)
    else:
        new_text = insert_claims_section(text, block)

    args.page.write_text(new_text, encoding="utf-8")

    print(f"claim id: {cid}")
    print("wrote:")
    print(block, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
