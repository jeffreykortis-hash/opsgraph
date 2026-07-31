# Graph Schema

The graph is projected from markdown. This document defines what gets projected and the frontmatter contract that makes projection possible. Canonical DDL lives in [`../schema/graph.cypher`](../schema/graph.cypher).

## Node types

Carried over from the wiki's existing page taxonomy, plus `Claim`, which is the new primitive.

| Node | ID prefix | Source in markdown | Notes |
|---|---|---|---|
| `Source` | `source:` | `raw/**/*.md` | Immutable. One per collected artifact. |
| `Claim` | `claim:` | `## Claims` list items | Atomic assertion. Must have provenance. |
| `Account` | `account:` | `wiki/accounts/*.md` | Customer or prospect. |
| `Person` | `person:` | `wiki/people/*.md` | Contact, teammate, analyst. |
| `Org` | `org:` | `wiki/orgs/*.md` | Vendor, competitor, partner. |
| `Product` | `product:` | `wiki/products/*.md` | Sigma features and competitor products alike. |
| `Concept` | `concept:` | `wiki/concepts/*.md` | warehouse-native, semantic layer, POV motion. |
| `Playbook` | `playbook:` | `wiki/playbooks/*.md` | Discovery questions, objections, demo flows. |
| `Opportunity` | `opp:` | projected from Sigma/Snowflake | Not hand-authored. Refreshed, not merged. |
| `Synthesis` | `synth:` | `wiki/synthesis/*.md` | Dated rollup. Must cite claims. |

IDs are slugs, lowercase, hyphenated, stable forever. Renaming an entity means adding an alias, never changing the ID. A changed ID silently orphans every edge pointing at it.

## Edge types

| Edge | From → To | Properties | Meaning |
|---|---|---|---|
| `ASSERTS` | Source → Claim | `span`, `confidence` | Provenance. **Every claim needs ≥1.** |
| `ABOUT` | Claim → Account\|Product\|Concept\|Org\|Person | n/a | What the claim concerns. |
| `CONTRADICTS` | Claim → Claim | `detected_at`, `resolved` | Symmetric in meaning, stored once. |
| `SUPERSEDES` | Claim → Claim | `reason` | Newer claim replaces older. Resolves a contradiction. |
| `SUPPORTS` | Claim → Claim | n/a | Independent corroboration. Raises confidence. |
| `MENTIONS` | Source → any | `span` | Weaker than ASSERTS. No assertion made. |
| `WORKS_AT` | Person → Account\|Org | `title`, `as_of` | |
| `HAS_OPPORTUNITY` | Account → Opportunity | n/a | |
| `COVERED_BY` | Opportunity → Person | `role` | `role` ∈ AE, SA, Field CTO. Powers the coverage audit. |
| `COMPETES_WITH` | Product → Product | `dimension` | |
| `COUNTERS` | Playbook → Claim | n/a | This playbook answers this objection. |
| `RELATES_TO` | Concept → Concept | n/a | From `[[wikilinks]]` between concept pages. |
| `DERIVED_FROM` | Synthesis → Claim | n/a | Mandatory on every synthesis node. |

## Invariants

Enforced by `graph-lint`. The first two are blocking; the rest are advisory.

1. **No orphan claims.** Every `Claim` has at least one inbound `ASSERTS`. A claim without a source is not knowledge, it is an assertion the pipeline made up.
2. **No orphan synthesis.** Every `Synthesis` has at least one `DERIVED_FROM`.
3. **Contradictions are resolved or acknowledged.** A `CONTRADICTS` edge older than 14 days with `resolved: false` and no `SUPERSEDES` is a lint failure.
4. **Spans resolve.** Every `ASSERTS.span` points at a line range that exists in the raw file.
5. **No self-reference.** No `CONTRADICTS`, `SUPPORTS`, or `SUPERSEDES` from a claim to itself.
6. **Confidence is earned.** A page with `confidence: high` and one supporting source is a lint flag. High confidence requires ≥2 independent sources.

## Frontmatter contract

Wiki pages:

```yaml
---
id: account:acme-corp
type: account
created: 2026-03-14
updated: 2026-07-31
confidence: medium        # low | medium | high
visibility: team          # private | team | org
aliases: [Acme, Acme Corporation, ACME]
sources: [2026-07-22__gong__acme-tech-eval]
---
```

Raw sources:

```yaml
---
id: source:2026-07-22__gong__acme-tech-eval
source_type: gong         # gong | granola | email | github | web | release_note | deck | slack
captured_at: 2026-07-22T14:03:00Z
origin_url: https://...
participants: [person:jane-doe, person:jeff-kortis]
sensitivity: customer     # public | internal | customer | restricted
sha256: 8f2a1b...
---
```

`sensitivity` is set by the collector and never edited afterwards. It drives extractor routing per SPEC §7, so a wrong value here means customer content silently going to the wrong provider.

## Claim syntax

Claims live in a `## Claims` section on any entity page:

```markdown
## Claims

- Databricks AI/BI has no write-back to the warehouse. ^c-8f2a1b
  <!-- src: raw/gong/2026-07-22__acme-tech-eval__8f2a1b.md#L142-L149 conf:high about:product:databricks-aibi -->

- Acme's FP&A team evaluated Sigma specifically for planning write-back. ^c-3d91ff
  <!-- src: raw/gong/2026-07-22__acme-tech-eval__8f2a1b.md#L88-L94 conf:high about:account:acme-corp -->
```

The `^c-xxxxxx` block ref is the node ID (Obsidian-compatible, so it stays clickable if you open the wiki there). The HTML comment carries provenance: invisible when rendered, trivially parseable, and diffs cleanly in review.

Contradictions keep the existing callout format, with the graph edge added:

```markdown
> [!contradiction] 2026-07-31
> Claim ^c-8f2a1b says AI/BI has no write-back. Claim ^c-b02e14 (2026-07-29 release
> notes) describes a preview write-back path. Not yet resolved. Preview scope unclear.
<!-- contradicts: c-8f2a1b <-> c-b02e14 resolved:false -->
```

## Queries this schema is built to answer

The point of the graph is the multi-hop questions the wiki cannot do. These are the ones that justified the schema:

```cypher
// Open deals >$100k at accounts where someone raised the Genie objection in 60 days,
// and what we said back.
MATCH (a:Account)-[:HAS_OPPORTUNITY]->(o:Opportunity)
WHERE o.acv > 100000 AND o.stage <> 'Closed'
MATCH (c:Claim)-[:ABOUT]->(a)
MATCH (s:Source)-[:ASSERTS]->(c)
WHERE c.subject_id = 'product:databricks-genie'
  AND s.captured_at > date() - 60
OPTIONAL MATCH (p:Playbook)-[:COUNTERS]->(c)
RETURN a.name, o.acv, c.text, s.captured_at, collect(p.name) AS counters
ORDER BY o.acv DESC;
```

```cypher
// Unresolved contradictions, oldest first.
MATCH (c1:Claim)-[r:CONTRADICTS]->(c2:Claim)
WHERE r.resolved = false AND NOT (c1)-[:SUPERSEDES]->(c2)
RETURN c1.text, c2.text, r.detected_at ORDER BY r.detected_at;
```

```cypher
// Coverage audit, replacing the manual two-source join.
MATCH (a:Account)-[:HAS_OPPORTUNITY]->(o:Opportunity)
WHERE o.acv >= 100000 AND o.stage <> 'Closed'
  AND NOT (o)-[:COVERED_BY {role:'SA'}]->()
  AND NOT (o)-[:COVERED_BY {role:'Field CTO'}]->()
RETURN a.name, o.name, o.acv ORDER BY o.acv DESC;
```

```cypher
// Single-source claims driving high-confidence pages. Where the corpus is overconfident.
MATCH (s:Source)-[:ASSERTS]->(c:Claim)-[:ABOUT]->(e)
WHERE e.confidence = 'high'
WITH e, c, count(DISTINCT s) AS sources WHERE sources = 1
RETURN e.id, count(c) AS thin_claims ORDER BY thin_claims DESC;
```

```cypher
// What to ingest next: entities mentioned often, with no page of their own.
MATCH (s:Source)-[:MENTIONS]->(e)
WHERE e.stub = true
RETURN e.id, count(s) AS mentions ORDER BY mentions DESC LIMIT 20;
```

That last one replaces the "notable gaps surfaced" step in `se-wiki-ingest`, which currently depends on the extractor happening to notice.
