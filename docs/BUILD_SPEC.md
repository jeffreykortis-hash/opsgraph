# Build Spec for Claude Code

A task list with a Definition of Done for each task, meant to be handed to
Claude Code and executed against. `docs/SPEC.md` is the narrative
architecture document; read it for *why*. This document is the *what*,
scoped down to work a coding agent can actually implement and verify, as
opposed to the swarm's droid prompts, which are instructions for an LLM
making judgement calls, not code with a deterministic pass/fail.

Give Claude Code this file directly, or point it here from a session:
"Read docs/BUILD_SPEC.md and execute it in order."

## Scope

**In scope**: the deterministic parts of the pipeline. Code that has a right
answer and can be tested. Repo scaffolding, the projector, its test suite,
CI, and small tools that reduce hand-authoring error in phase 1.

**Out of scope, explicitly.** Do not write code for these; they stay as
droid prompts run by Factory (`.factory/droids/`), because they require
judgement, not a deterministic procedure:

- Collecting from Granola, Gmail, GitHub, or the web
- Extracting claims from a source
- Resolving entities (beyond the read-only helper in D5)
- Writing to `wiki/`
- Anything that calls an LLM API or an MCP server

If a task below seems to require calling a model, stop and say so instead of
implementing it. That is a sign the task belongs in `.factory/droids/`, not
here.

## Order

D1 through D4 have no dependencies on each other and can be done in any
order. D5 depends on D2 (needs `schema/entities.json` to exist). D6 depends
on D1 and D3 (CI runs the test suite).

---

## D1: Test suite for the projector

**Goal.** `scripts/project_graph.py` was hand-verified against a throwaway
fixture during design, but nothing is committed. Give it a real, repeatable
test suite.

**Files.** `tests/fixtures/` (a small synthetic wiki + raw corpus, committed),
`tests/test_project_graph.py`, `tests/conftest.py` if needed.

**Build.**

1. Commit a fixture corpus under `tests/fixtures/clean/` that exercises the
   happy path: one `Source`, one `Product` page with two claims (including
   one `about:` cross-reference to a `Concept`), one `Account` page, one
   `Concept` page with a wikilink to a page that doesn't exist yet (to
   exercise stub creation), one `Synthesis` page with a correct
   `DERIVED_FROM`, and one resolved `> [!contradiction]` callout.
2. Commit a second fixture under `tests/fixtures/broken/` with the four
   violations already tested by hand during design: a claim with no
   provenance comment, a `CONTRADICTS` edge pointing at itself, an `ASSERTS`
   citing a source that doesn't exist, and more than 6 aliases on one entity.
3. Write tests asserting:
   - `clean/` projects with `problems == []` and exit code `0` under
     `--strict`.
   - `broken/` produces exactly the four expected problems (match on
     substring, not exact string, so wording changes don't break the test)
     and exits `1` under `--strict`.
   - Node and edge counts in `clean/` match a hand-computed expectation.
   - Re-running the projector twice on the same fixture produces byte-identical
     `nodes.jsonl` and `edges.jsonl` (determinism, per SPEC's core design
     principle: same markdown in, same graph out, always).
   - A wikilink to a nonexistent concept page creates a stub with `stub: true`,
     not a dangling-edge problem.

**Definition of Done.**

```bash
pip install pytest --break-system-packages
pytest tests/ -v
```

All tests pass. `pytest tests/` exits 0.

**Non-negotiables.** Fixtures are the test, not incidental data. If you
change a fixture to make a test pass, you are probably hiding a real bug in
the projector instead of fixing it. If a projector change is genuinely
needed to make a test pass, say so explicitly before making it.

---

## D2: Entity registry scaffold

**Goal.** `schema/entities.json` is referenced by every droid prompt and by
`docs/SPEC.md` §4.3 but doesn't exist yet. The resolver droid needs a real
file to read and update, not a missing path.

**Files.** `schema/entities.json`, `schema/entities.schema.json` (a JSON
Schema describing the shape, so validation isn't just eyeballing it).

**Build.**

```json
{
  "version": 1,
  "entities": []
}
```

Each entry in `entities`, once populated, has the shape:

```json
{
  "id": "account:acme-corp",
  "type": "account",
  "aliases": ["Acme", "ACME"],
  "stub": false,
  "created": "2026-07-31"
}
```

Write `schema/entities.schema.json` as a real JSON Schema matching that
shape, with `id` required and matching the `^[a-z_]+:[a-z0-9._-]+$` pattern
used everywhere else in this repo (see `PROV` regex in
`scripts/project_graph.py` for the canonical pattern).

**Definition of Done.**

```bash
python3 -c "import json; json.load(open('schema/entities.json'))"
python3 -c "
import json, jsonschema
schema = json.load(open('schema/entities.schema.json'))
data = json.load(open('schema/entities.json'))
jsonschema.validate(data, schema)
print('valid')
"
```

Both commands succeed. `pip install jsonschema --break-system-packages` if
needed; add it to `requirements.txt` if you do.

---

## D3: Watermark and staging scaffolding

**Goal.** Collectors read `.opsgraph/watermarks.json` per
`docs/SPEC.md` §4.1 and the `collector` droid prompt. It doesn't exist.
`staging/` is gitignored but needs to exist so a fresh clone doesn't error
on first write.

**Files.** `.opsgraph/watermarks.json`, `staging/.gitkeep`, `graph/.gitkeep`,
`briefs/.gitkeep`.

**Build.**

```json
{
  "granola": null,
  "gmail": null,
  "github": null,
  "web": null,
  "release_note": null,
  "deck": null,
  "slack": null
}
```

`null` signals "no watermark yet"; the collector droid prompt already
specifies that this means "default to the last 7 days" on first run. Don't
change that convention here, just make the file exist with the right shape.

**Definition of Done.**

```bash
python3 -c "import json; d = json.load(open('.opsgraph/watermarks.json')); assert all(v is None for v in d.values())"
git status --porcelain staging graph briefs   # tracked only via .gitkeep, dirs otherwise ignored
```

---

## D4: CI

**Goal.** Every PR should run the projector and the test suite before a
human looks at it. This is the automated half of the validator's job; it
catches mechanical failures so `.factory/droids/validator.md` can focus on
judgement calls.

**Files.** `.github/workflows/ci.yml`.

**Build.** A workflow that on every push and PR:

1. Checks out the repo.
2. Sets up Python 3.11+.
3. `pip install -r requirements.txt --break-system-packages`, plus `pytest`
   and `jsonschema`.
4. Runs `pytest tests/ -v`.
5. Runs `python3 scripts/project_graph.py --strict` and fails the build on a
   non-zero exit.
6. Runs the secret scan from `bootstrap.sh` in scan-only mode (don't shell out
   to the whole script; extract just the `grep -rInE` pattern into its own
   step, or refactor `bootstrap.sh`'s scan into a small standalone function
   both can call, whichever is less duplication).

**Definition of Done.** Push a branch with a deliberately broken fixture
(reuse `tests/fixtures/broken/`, or a copy at repo root under `wiki/` for
this test only, then remove it) and confirm the workflow fails red. Then
confirm it goes green on `main` as committed.

**Non-negotiables.** CI is read-only. It must never write back to the repo,
create a PR, or auto-fix anything, matching the "humans gate writes" design
principle in `docs/SPEC.md` §2.

---

## D5: Fuzzy-match candidate helper

**Goal.** The `resolver` droid (`.factory/droids/resolver.md`) proposes
fuzzy entity matches for human review rather than auto-merging, per
`docs/SPEC.md` §4.3. Right now that fuzzy matching is entirely inside the
droid's own reasoning. Give it a deterministic, testable helper it can shell
out to instead of reinventing string-matching logic on every run.

**Files.** `scripts/match_candidates.py`.

**Interface.**

```bash
python3 scripts/match_candidates.py --surface "Acme Corp" --threshold 0.82
```

Reads `schema/entities.json`, normalizes the input surface form (lowercase,
strip common corporate suffixes: `Corp`, `Corporation`, `Inc`, `LLC`,
`Ltd`), and prints JSON to stdout:

```json
{"surface": "Acme Corp", "candidates": [
  {"id": "account:acme-corp", "score": 0.94, "matched_on": "alias:Acme"}
]}
```

Empty `candidates` list if nothing clears the threshold. This tool never
writes to `schema/entities.json`. It only reads and reports. The resolver
droid decides what to do with its output; this script has no opinion about
whether a match should be applied.

**Definition of Done.** Unit tests in `tests/test_match_candidates.py`
covering: exact alias match scores 1.0, corporate-suffix-stripped match
scores high but not 1.0, a genuinely different company scores below
threshold and returns empty, and the tool never modifies
`schema/entities.json` (assert file mtime and hash unchanged after running).

---

## D6: Claim-authoring helper

**Goal.** Phase 1 of `docs/SPEC.md`'s Build Order is hand-writing `## Claims`
sections on ten pages. Doing that by hand means retyping the exact syntax
from `docs/graph-schema.md` (the `^c-xxxxxx` block ref, the HTML provenance
comment, the field order) every time, which is exactly the kind of
mechanical step that's easy to get subtly wrong in a way the validator then
has to catch.

**Files.** `scripts/new_claim.py`.

**Interface.**

```bash
python3 scripts/new_claim.py \
  --page wiki/products/databricks-aibi.md \
  --text "Databricks AI/BI has no write-back to the warehouse." \
  --source raw/gong/2026-07-22__acme-tech-eval__8f2a1b.md \
  --span L142-L149 \
  --confidence high \
  --about product:databricks-aibi
```

Behavior:

- Generates a random 6-char lowercase-hex claim ID (`c-` prefix), checked
  against existing IDs in the target page (and ideally the whole `wiki/` tree)
  for collision before writing.
- If `--page` has no `## Claims` section yet, creates one at the end of the
  file. If it exists, appends to it.
- Validates `--source` exists on disk and `--span` matches
  `^L\d+(-L\d+)?$` before writing anything. Refuses to write a claim whose
  source file doesn't exist. This is the one thing worth being strict about:
  a helper that writes an unverifiable provenance comment is worse than no
  helper.
- Writes the exact syntax from `docs/graph-schema.md`, byte-for-byte, so
  `scripts/project_graph.py` parses it without modification.
- Prints the claim ID it generated and the exact lines it wrote, then exits.
  Makes no other edits to the file (no frontmatter touch, no reordering).

**Definition of Done.**

```bash
python3 scripts/new_claim.py --page tests/fixtures/clean/wiki/products/sample.md \
  --text "Test claim for D6." --source tests/fixtures/clean/raw/sample.md \
  --span L1-L2 --confidence low
python3 scripts/project_graph.py --root tests/fixtures/clean --no-db --strict
```

The new claim projects cleanly with no new problems introduced. Running the
tool twice produces two distinct claim IDs, not a collision or an overwrite.

---

## When you're done with all six

Run, from the repo root:

```bash
pytest tests/ -v
python3 scripts/project_graph.py --strict
```

Both clean. Then stop and report what you built, rather than moving on to
writing real wiki content or running a mission; those are phase 1 and phase
4 of `docs/SPEC.md`'s Build Order, and phase 1 in particular needs a human
to pick the ten pages and supply a real source, which isn't something to
decide unilaterally.
