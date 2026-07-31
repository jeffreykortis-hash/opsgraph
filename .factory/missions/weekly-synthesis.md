# Mission: weekly-synthesis

Monday 07:00. Target 30 minutes.

## Goal

Answer three questions from the graph, not from memory: what changed materially
this week, what the corpus now contradicts itself about, and where it is too thin
to trust.

## Milestones

### 1. Delta
Query claims with `asserted_at` in the last 7 days. Group by subject. Rank by
consequence, meaning claims touching open pipeline or active competitive threads
outrank interesting-but-inert ones. Volume is not consequence.

### 2. Contradiction queue
All `CONTRADICTS` edges with `resolved: false`, oldest first. For each: both
claims, both sources, and what evidence would settle it. Do not resolve them.
Anything unresolved past 14 days gets escalated in the report.

### 3. Thin coverage
Entities with `confidence: high` resting on a single source. Frequently
mentioned stubs with no page. Claims older than 90 days on volatile subjects
(competitor capabilities, pricing, roadmap) still presented as current.

### 4. Write
`wiki/synthesis/{YYYY-MM-DD}__weekly.md`. `DERIVED_FROM` edges on every
assertion. Apply `jeff-writing-style`.

### 5. Ingest queue
From the mention-count-without-page query, produce a ranked list of what to
ingest next week. This replaces noticing gaps by accident.

## Guardrails

Read-only against `wiki/` except for the synthesis page. This mission does not
extract, resolve, or link. If it wants to fix something it found, it says so in
the report and stops.
