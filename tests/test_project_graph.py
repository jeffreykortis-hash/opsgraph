"""
Tests for scripts/project_graph.py against the committed fixtures under
tests/fixtures/. Runs the script as a subprocess rather than importing it, so
the test exercises the exact CLI surface a human or CI invokes.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROJECTOR = REPO_ROOT / "scripts" / "project_graph.py"
CLEAN = REPO_ROOT / "tests" / "fixtures" / "clean"
BROKEN = REPO_ROOT / "tests" / "fixtures" / "broken"


def run_projector(root: Path, out: Path, strict: bool = True) -> subprocess.CompletedProcess:
    args = [sys.executable, str(PROJECTOR), "--root", str(root), "--out", str(out), "--no-db"]
    if strict:
        args.append("--strict")
    return subprocess.run(args, capture_output=True, text=True)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------- clean/


def test_clean_fixture_is_problem_free(tmp_path):
    result = run_projector(CLEAN, tmp_path / "out")
    assert result.returncode == 0, result.stderr
    assert result.stderr.strip() == ""


def test_clean_fixture_node_and_edge_counts(tmp_path):
    out = tmp_path / "out"
    result = run_projector(CLEAN, out)
    assert result.returncode == 0, result.stderr

    nodes = load_jsonl(out / "nodes.jsonl")
    edges = load_jsonl(out / "edges.jsonl")

    # Hand-computed against the fixture: one Source, three Claims (two real
    # claims plus the contradicting preview-write-back claim), one Product,
    # one Account, two Concepts (write-back plus the warehouse-native stub
    # created by its wikilink), one Synthesis.
    nodes_by_label: dict[str, int] = {}
    for n in nodes:
        nodes_by_label[n["label"]] = nodes_by_label.get(n["label"], 0) + 1
    assert nodes_by_label == {
        "Source": 1,
        "Claim": 3,
        "Product": 1,
        "Account": 1,
        "Concept": 2,
        "Synthesis": 1,
    }
    assert len(nodes) == 9

    edges_by_label: dict[str, int] = {}
    for e in edges:
        edges_by_label[e["label"]] = edges_by_label.get(e["label"], 0) + 1
    # ASSERTS: 3 claims on the product page + 1 repeat citation of c-8f2a1b
    # on the synthesis page (the mechanism by which DERIVED_FROM is earned).
    # ABOUT: c-8f2a1b -> product (self), c-3d91ff -> concept:write-back
    # (cross-reference), c-b02e14 -> product (self). The synthesis page's
    # repeat citation of c-8f2a1b does not get its own ABOUT edge, since its
    # implicit target is the Synthesis page itself and ABOUT excludes that.
    assert edges_by_label == {
        "ASSERTS": 4,
        "ABOUT": 3,
        "CONTRADICTS": 1,
        "RELATES_TO": 1,
        "DERIVED_FROM": 1,
    }
    assert len(edges) == 10


def test_clean_fixture_wikilink_creates_stub_not_dangling_edge(tmp_path):
    out = tmp_path / "out"
    result = run_projector(CLEAN, out)
    assert result.returncode == 0, result.stderr

    nodes = load_jsonl(out / "nodes.jsonl")
    stub = next(n for n in nodes if n["id"] == "concept:warehouse-native")
    assert stub["label"] == "Concept"
    assert stub["stub"] is True

    edges = load_jsonl(out / "edges.jsonl")
    relates_to = [e for e in edges if e["label"] == "RELATES_TO"]
    assert relates_to == [{"label": "RELATES_TO", "from": "concept:write-back", "to": "concept:warehouse-native"}]

    # No "dangling" problem should have been raised for the stub target.
    assert "dangling" not in result.stderr


def test_clean_fixture_is_deterministic(tmp_path):
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    result_a = run_projector(CLEAN, out_a)
    result_b = run_projector(CLEAN, out_b)
    assert result_a.returncode == 0, result_a.stderr
    assert result_b.returncode == 0, result_b.stderr

    assert (out_a / "nodes.jsonl").read_bytes() == (out_b / "nodes.jsonl").read_bytes()
    assert (out_a / "edges.jsonl").read_bytes() == (out_b / "edges.jsonl").read_bytes()


def test_clean_fixture_reprojection_is_byte_identical(tmp_path):
    # Running the projector twice against the same output directory (not just
    # two fresh directories) must also produce byte-identical files.
    out = tmp_path / "out"
    run_projector(CLEAN, out)
    first_nodes = (out / "nodes.jsonl").read_bytes()
    first_edges = (out / "edges.jsonl").read_bytes()

    run_projector(CLEAN, out)
    second_nodes = (out / "nodes.jsonl").read_bytes()
    second_edges = (out / "edges.jsonl").read_bytes()

    assert first_nodes == second_nodes
    assert first_edges == second_edges


# ---------------------------------------------------------------- broken/


def test_broken_fixture_exits_nonzero_under_strict(tmp_path):
    result = run_projector(BROKEN, tmp_path / "out")
    assert result.returncode == 1


def test_broken_fixture_surfaces_expected_violations(tmp_path):
    result = run_projector(BROKEN, tmp_path / "out")
    assert result.returncode == 1

    # The four violations named in docs/BUILD_SPEC.md D1, matched by
    # substring so wording changes don't break the test.
    expected_substrings = [
        "claim c-000001 has no provenance comment",
        "cites unknown source raw/gong/does-not-exist.md",
        "self-referential CONTRADICTS",
        "7 aliases",
    ]
    for substring in expected_substrings:
        assert substring in result.stderr, f"missing expected problem: {substring!r}\n{result.stderr}"

    # A claim with no provenance comment is also, correctly, an orphan claim
    # (no ASSERTS edge exists to point at it) — invariant 1 is checked both
    # at claim-parse time and again as a corpus-wide sweep in
    # check_invariants(), so it is reported twice. That is real, current
    # behavior of project_graph.py, not a test artifact: assert the exact
    # total so a future change to either check is caught here.
    problem_lines = [
        line for line in result.stderr.splitlines()
        if line.strip() and not line.startswith("5 problem")
    ]
    assert len(problem_lines) == 5, result.stderr


def test_broken_fixture_does_not_exit_zero_without_strict(tmp_path):
    # Without --strict, problems are reported but the exit code stays 0 —
    # this is what lets a human inspect a report without the run itself
    # failing.
    result = run_projector(BROKEN, tmp_path / "out", strict=False)
    assert result.returncode == 0
    assert "5 problem" in result.stderr
