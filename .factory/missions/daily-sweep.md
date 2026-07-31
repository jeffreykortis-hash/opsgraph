# Mission: daily-sweep

Runs every weekday at 06:30. Target wall time under 15 minutes.

## Goal

Bring the graph current with everything that landed since the last run, and
produce a brief worth reading over coffee. Stage all writes on a branch. Commit
nothing to `main`.

## Success criteria

- Every new item in every enabled source is either in `raw/` or explicitly logged as skipped
- Every new raw file has claims extracted, or a stated reason it does not
- Validator returns `READY FOR REVIEW`
- Graph projects without error
- Brief written to `briefs/{YYYY-MM-DD}.md`
- Branch `opsgraph/{date}-daily` pushed with a PR open

## Milestones

### 1. Setup
Create branch `opsgraph/{date}-daily`. Read `.opsgraph/watermarks.json`. Report
which sources are enabled and their watermarks. If a source has no watermark and
no explicit first-run window, stop and ask.

### 2. Collect (parallel, max 4 workers)
Dispatch one `collector` per enabled source. Sources for the daily run:
`web`, `release_note`, `github`, `granola`.

Gmail is **not** in the daily sweep by default. Email is the highest-volume,
lowest-signal-density source and the one most likely to contain `restricted`
content. Add it deliberately, after the data-boundary decision in SPEC §7 is
settled, not as part of an initial rollout.

Collectors are independent. One failing does not block the others. Report
failures and continue.

### 3. Extract (parallel, max 6 workers)
One `extractor` per new raw file. Route by sensitivity per SPEC §7:
- `public` and `internal` → `custom:kimi-k3`
- `customer` → whichever extractor the data-boundary posture allows
- `restricted` → should not exist in `raw/`; if one does, halt the mission and report

Keep the system prompt and entity registry byte-identical across invocations so
they hit the prompt cache. Put the variable source content last.

### 4. Resolve (serial, 1 worker)
Single `resolver`. Must not start until every extractor has finished or failed.

### 5. Link (serial, 1 worker)
Single `linker`. Must not start until the resolver completes.

### 6. Validate
Single `validator` against the diff. On `BLOCK`: do not open a PR. Write the
failure report to `staging/validation-failed.md`, leave the branch in place, and
report. A blocked run is a normal outcome, not an error to work around.

### 7. Project and brief
Run `scripts/project_graph.py`. On success, dispatch `synthesizer` for the daily
brief. Commit, push, open the PR.

### 8. Report
Sources collected, claims extracted, pages touched, contradictions flagged,
stubs created, validator verdict, PR link, cost.

## Guardrails

- Never merge to `main`. Human merges.
- Never modify `raw/` beyond adding files.
- Never parallelize resolve or link.
- Never advance a watermark past a failed write.
- Halt on: more than 15 new stubs, more than 20 pages touched, any `restricted`
  content in `raw/`, or a span-integrity failure.
