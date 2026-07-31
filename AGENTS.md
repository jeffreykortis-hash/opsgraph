# AGENTS.md

Repository instructions for Factory Droid and any other agent working in this repo.
Read this before touching anything. Read `docs/SPEC.md` before changing architecture.

## What this repo is

A knowledge graph over an SE team's working corpus: meeting notes, email, GitHub
activity, vendor release notes, web research, and warehouse data. Markdown is the
source of truth. The graph is a derived, rebuildable index. A swarm of Factory
droids collects, extracts, resolves, links, and validates; a human merges.

## Layout

```
raw/          Immutable collected sources. Append only. Never edit.
wiki/         Markdown pages. The source of truth. Serial writes only.
staging/      Transient extractor output. Gitignored.
schema/       graph.cypher (DDL), entities.json (canonical registry)
graph/        Projected Kuzu DB + JSONL. Gitignored, rebuildable.
queries/      Saved Cypher.
scripts/      project_graph.py, query.py. Deterministic, no models.
briefs/       Generated output. Gitignored.
.factory/     Droid definitions, mission definitions, BYOK settings.
docs/         SPEC.md, graph-schema.md, operating-rhythm.md
CLAUDE.md     Wiki page types, templates, conventions. Authoritative for wiki prose.
```

## Rules that are not negotiable

1. **`raw/` is immutable.** Add files. Never modify or delete. Re-extraction
   against a better prompt is only possible if inputs are preserved byte-for-byte.
2. **Every claim needs provenance.** A claim with no resolvable `src:` span is a
   blocking lint failure. Do not add a claim you cannot cite to a line range.
3. **Never invent facts.** If a source does not say it, it does not go in. No
   inference chains, no plausible interpolation, no filling gaps.
4. **Serial writers.** `wiki/` and `schema/entities.json` have exactly one writer
   at a time. Never parallelize the resolver or linker. Parallel writes to a
   wikilink graph produce broken cross-references and duplicate entities.
5. **Never merge to `main`.** Work on `opsgraph/{date}-{mission}`. Open a PR. A
   human merges.
6. **Never auto-merge a fuzzy entity match.** Propose it in
   `staging/resolution-review.md`. Merging is one edit; unmerging after fifty
   claims attach to the wrong node is archaeology.
7. **Sensitivity is set at collection and never edited.** It routes extraction to
   a provider. A wrong value sends customer data somewhere it should not go.
8. **`restricted` content never enters `raw/`.** Drop it at collection and report.
   A filter that runs late is a filter that eventually does not run.

## Validation

```bash
python3 scripts/project_graph.py --strict     # must exit 0 before any PR
python3 scripts/query.py -f queries/contradiction-queue.cypher
```

`--strict` exits 1 on any invariant violation. Treat that as a build failure.

## Voice

Two registers, do not mix them.

**Wiki prose and docs** are neutral reference material in a product voice. No
em-dashes. No corporate register. Do **not** apply `jeff-writing-style` here.

**Briefs and synthesis pages** go out under Jeff's name. Apply
`jeff-writing-style`: no em-dashes, no hedging, no corporate tone, no AI tells, no
throat-clearing, no rhetorical-question openers. Start with the point.

## Existing skills this repo builds on

Do not reimplement these. Wrap them.

| Skill | Role here |
|---|---|
| `se-wiki-ingest` | Origin of the ingest flow, page types, contradiction handling |
| `se-wiki-query` | Query patterns the graph now answers in multiple hops |
| `se-wiki-lint` | Becomes the `graph-lint` mission |
| `daily-market-intel-brief` | Public-web collector + synthesizer for `daily-sweep` |
| `gong-call-review` | Gong collector + call-specific extraction prompt |
| `opportunity-coverage-audit` | Now `queries/coverage-gaps.cypher` |
| `databricks-competitive-intel` | Positioning frame for competitive synthesis |
| `jeff-writing-style` | Briefs and synthesis only, never wiki prose |

## Models

Set per droid in frontmatter, not globally. See `docs/SPEC.md` §6.

Extraction tier is Kimi K3 via BYOK. Validator and synthesizer are Claude, on
purpose: cross-family validation catches systematic extraction error that a
same-family validator shares. Do not "simplify" this by unifying the models.

K3 is always thinking and accepts `low`, `high`, `max` only, defaulting to `max`.
Set `low` explicitly on collectors; paying `max` reasoning for a mechanical tool
call is pure waste at scale.

If tool loops degrade after two or three turns, the harness is stripping
`reasoning_content`. K3 requires the full assistant message round-tripped. See
SPEC §6.4.

## Before you touch the schema

Changing `schema/graph.cypher` means rebuilding the graph and possibly rewriting
provenance comments across the corpus. Read `docs/graph-schema.md`, check the
invariants still hold, and say so in the PR. Schema changes are not routine.
