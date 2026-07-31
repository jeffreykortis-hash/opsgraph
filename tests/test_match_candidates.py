"""
Tests for scripts/match_candidates.py.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "match_candidates.py"
SAMPLE_ENTITIES = REPO_ROOT / "tests" / "fixtures" / "entities" / "sample.json"
REAL_ENTITIES = REPO_ROOT / "schema" / "entities.json"


def run(surface: str, threshold: float = 0.82, entities: Path = SAMPLE_ENTITIES) -> dict:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--surface", surface,
         "--threshold", str(threshold), "--entities", str(entities)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_exact_alias_match_scores_one():
    out = run("Acme")
    top = out["candidates"][0]
    assert top["id"] == "account:acme-corp"
    assert top["score"] == 1.0
    assert top["matched_on"] == "alias:Acme"


def test_corporate_suffix_stripped_match_scores_high_but_not_one():
    # "Acme Corporation" is not a literal alias (aliases are just "Acme" and
    # "ACME") and is not identical to the id-derived name ("acme corp"), so
    # this can only match via suffix-stripped normalization, not a raw exact
    # hit.
    out = run("Acme Corporation")
    top = out["candidates"][0]
    assert top["id"] == "account:acme-corp"
    assert 0.9 <= top["score"] < 1.0
    assert top["score"] == 0.95


def test_genuinely_different_company_scores_below_threshold():
    out = run("Umbrella Holdings LLC")
    assert out["candidates"] == []


def test_never_modifies_entities_json():
    before_bytes = REAL_ENTITIES.read_bytes()
    before_hash = hashlib.sha256(before_bytes).hexdigest()
    before_mtime = REAL_ENTITIES.stat().st_mtime_ns

    run("Acme Corp", entities=REAL_ENTITIES)

    after_bytes = REAL_ENTITIES.read_bytes()
    after_hash = hashlib.sha256(after_bytes).hexdigest()
    after_mtime = REAL_ENTITIES.stat().st_mtime_ns

    assert before_hash == after_hash
    assert before_mtime == after_mtime
    assert before_bytes == after_bytes
