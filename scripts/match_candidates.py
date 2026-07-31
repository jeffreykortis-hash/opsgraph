#!/usr/bin/env python3
"""
match_candidates.py — deterministic fuzzy-match helper for the resolver.

Reads schema/entities.json, compares a surface form against every entity's
id-derived name and aliases, and prints JSON candidates above a threshold.
Read-only: never writes to schema/entities.json. The resolver droid decides
what to do with the output; this script has no opinion about whether a match
should be applied.

Usage:
    python3 scripts/match_candidates.py --surface "Acme Corp" --threshold 0.82
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ENTITIES_PATH = REPO_ROOT / "schema" / "entities.json"

CORPORATE_SUFFIXES = {"corp", "corporation", "inc", "llc", "ltd"}

# A match that is exact only after suffix-stripping is real signal, but it is
# not the same confidence as two strings that were identical to begin with.
# Fixed just below 1.0 rather than computed, so the distinction is legible
# instead of an artifact of whatever difflib.ratio happens to return.
SUFFIX_STRIPPED_EXACT_SCORE = 0.95


def loose(s: str) -> str:
    """Lowercase, punctuation-light form. No suffix stripping."""
    return re.sub(r"[.,]", "", s.lower()).strip()


def normalize(s: str) -> str:
    """loose() plus stripping a trailing corporate suffix word."""
    words = loose(s).split()
    while words and words[-1] in CORPORATE_SUFFIXES:
        words.pop()
    return " ".join(words)


def id_derived_name(entity_id: str) -> str:
    tail = entity_id.split(":", 1)[-1]
    return tail.replace("-", " ").replace("_", " ")


def score(surface: str, candidate: str) -> float:
    if loose(surface) == loose(candidate):
        return 1.0
    if normalize(surface) == normalize(candidate):
        return SUFFIX_STRIPPED_EXACT_SCORE
    return difflib.SequenceMatcher(None, normalize(surface), normalize(candidate)).ratio()


def best_match_for_entity(surface: str, entity: dict[str, Any]) -> tuple[float, str] | None:
    """Best (score, matched_on) for one entity, or None if it has no comparable text."""
    best: tuple[float, str] | None = None

    candidates = [("id", id_derived_name(entity["id"]))]
    for alias in entity.get("aliases") or []:
        candidates.append((f"alias:{alias}", alias))

    for matched_on, text in candidates:
        s = score(surface, text)
        if best is None or s > best[0]:
            best = (s, matched_on)
    return best


def find_candidates(surface: str, threshold: float, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for entity in entities:
        match = best_match_for_entity(surface, entity)
        if match is None:
            continue
        s, matched_on = match
        if s >= threshold:
            results.append({"id": entity["id"], "score": round(s, 4), "matched_on": matched_on})
    results.sort(key=lambda c: c["score"], reverse=True)
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--surface", required=True, help="mention surface form to match")
    ap.add_argument("--threshold", type=float, default=0.82)
    ap.add_argument("--entities", type=Path, default=ENTITIES_PATH)
    args = ap.parse_args()

    registry = json.loads(args.entities.read_text(encoding="utf-8"))
    entities = registry.get("entities", [])

    candidates = find_candidates(args.surface, args.threshold, entities)
    print(json.dumps({"surface": args.surface, "candidates": candidates}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
