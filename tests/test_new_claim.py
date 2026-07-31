"""
Tests for scripts/new_claim.py.

Uses a fresh tmp_path fixture per test rather than the committed
tests/fixtures/clean/ corpus, since new_claim.py writes to disk and must not
perturb the node/edge counts tests/test_project_graph.py asserts against
tests/fixtures/clean/.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NEW_CLAIM = REPO_ROOT / "scripts" / "new_claim.py"
PROJECTOR = REPO_ROOT / "scripts" / "project_graph.py"

SAMPLE_PAGE = """---
id: product:sample
type: product
created: 2026-07-01
updated: 2026-07-01
confidence: low
visibility: team
aliases: []
---

A minimal fixture product page for testing scripts/new_claim.py.
"""

SAMPLE_SOURCE = """---
source_type: web
captured_at: 2026-07-01T00:00:00Z
origin_url: https://example.com/sample
sensitivity: public
sha256: 0000000000000000000000000000000000000000000000000000000000
---

Line one of the sample source.
Line two of the sample source.
"""


def make_corpus(tmp_path: Path) -> tuple[Path, Path]:
    page = tmp_path / "wiki" / "products" / "sample.md"
    source = tmp_path / "raw" / "sample.md"
    page.parent.mkdir(parents=True)
    source.parent.mkdir(parents=True)
    page.write_text(SAMPLE_PAGE, encoding="utf-8")
    source.write_text(SAMPLE_SOURCE, encoding="utf-8")
    return page, source


def run_new_claim(root: Path, **kwargs) -> subprocess.CompletedProcess:
    args = [sys.executable, str(NEW_CLAIM),
            "--page", kwargs.get("page", "wiki/products/sample.md"),
            "--text", kwargs.get("text", "Test claim for D6."),
            "--source", kwargs.get("source", "raw/sample.md"),
            "--span", kwargs.get("span", "L1-L2"),
            "--confidence", kwargs.get("confidence", "low")]
    if kwargs.get("about"):
        args += ["--about", kwargs["about"]]
    return subprocess.run(args, capture_output=True, text=True, cwd=root)


def run_projector(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(PROJECTOR), "--root", str(root), "--no-db", "--strict"],
        capture_output=True, text=True,
    )


def test_creates_claims_section_and_projects_cleanly(tmp_path):
    page, _source = make_corpus(tmp_path)
    original = page.read_text(encoding="utf-8")

    result = run_new_claim(tmp_path)
    assert result.returncode == 0, result.stderr

    new_text = page.read_text(encoding="utf-8")
    assert new_text.startswith(original)
    assert "## Claims" in new_text
    assert "Test claim for D6." in new_text
    assert re.search(r"\^c-[0-9a-f]{6}", new_text)
    assert "<!-- src: raw/sample.md#L1-L2 conf:low -->" in new_text

    proj = run_projector(tmp_path)
    assert proj.returncode == 0, proj.stderr


def test_running_twice_produces_two_distinct_ids_no_overwrite(tmp_path):
    make_corpus(tmp_path)

    first = run_new_claim(tmp_path, text="First claim.")
    assert first.returncode == 0, first.stderr
    second = run_new_claim(tmp_path, text="Second claim.")
    assert second.returncode == 0, second.stderr

    first_id = re.search(r"claim id: (c-[0-9a-f]{6})", first.stdout).group(1)
    second_id = re.search(r"claim id: (c-[0-9a-f]{6})", second.stdout).group(1)
    assert first_id != second_id

    page = tmp_path / "wiki" / "products" / "sample.md"
    text = page.read_text(encoding="utf-8")
    assert text.count("## Claims") == 1
    assert "First claim." in text
    assert "Second claim." in text
    assert text.count(f"^{first_id}") == 1
    assert text.count(f"^{second_id}") == 1

    proj = run_projector(tmp_path)
    assert proj.returncode == 0, proj.stderr


def test_about_flag_written_to_provenance_comment(tmp_path):
    make_corpus(tmp_path)
    result = run_new_claim(tmp_path, about="concept:sample-concept")
    assert result.returncode == 0, result.stderr
    page = tmp_path / "wiki" / "products" / "sample.md"
    assert "about:concept:sample-concept" in page.read_text(encoding="utf-8")


def test_refuses_missing_source_and_writes_nothing(tmp_path):
    page, _source = make_corpus(tmp_path)
    original = page.read_text(encoding="utf-8")

    result = run_new_claim(tmp_path, source="raw/does-not-exist.md")
    assert result.returncode != 0
    assert page.read_text(encoding="utf-8") == original


def test_refuses_invalid_span_and_writes_nothing(tmp_path):
    page, _source = make_corpus(tmp_path)
    original = page.read_text(encoding="utf-8")

    result = run_new_claim(tmp_path, span="not-a-span")
    assert result.returncode != 0
    assert page.read_text(encoding="utf-8") == original


def test_appends_to_existing_claims_section_without_disturbing_it(tmp_path):
    page, _source = make_corpus(tmp_path)
    run_new_claim(tmp_path, text="First claim.")
    before_second_run = page.read_text(encoding="utf-8")

    run_new_claim(tmp_path, text="Second claim.")
    after = page.read_text(encoding="utf-8")

    # Everything from the first run must still be present verbatim; the
    # second run only appends.
    assert before_second_run.splitlines()[0] in after
    first_claim_line = next(l for l in before_second_run.splitlines() if "First claim." in l)
    assert first_claim_line in after
