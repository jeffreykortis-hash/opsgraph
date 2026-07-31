# Mission: graph-lint

Biweekly, Friday. Target 20 minutes. Reports only. Never auto-fixes.

The graph equivalent of `se-wiki-lint`, with the checks expressed as traversals
instead of file scans.

## Checks

1. **Orphan claims.** Any `Claim` with no inbound `ASSERTS`. Blocking invariant
   violation; should be impossible if the validator is working. If one appears,
   that is a bug in the validator and is the actual finding.
2. **Orphan synthesis.** Any `Synthesis` with no `DERIVED_FROM`.
3. **Broken spans.** `ASSERTS.span` pointing at a range that no longer resolves.
4. **Stale contradictions.** `resolved: false`, older than 14 days, no `SUPERSEDES`.
5. **Orphan pages.** Entity nodes with no inbound edges at all. Excludes
   `index`, `log`, `hot`.
6. **Overconfident pages.** `confidence: high` with one supporting source.
7. **Stale volatile claims.** Competitor capability, pricing, and roadmap claims
   older than 90 days with no corroborating recent claim.
8. **Duplicate entity candidates.** Pairs above fuzzy threshold both still
   existing. Cross-check against `staging/resolution-review.md` for proposals
   never actioned.
9. **Entity drift.** Entities whose alias list has grown past 6 entries, which
   usually means two real entities got merged.
10. **Ingest gaps.** Top mentioned stubs with no page.

## Output

A checklist grouped by severity, with the Cypher that produced each finding so
any result can be re-run and verified by hand. Propose fixes. Apply none.
Humans review and approve, exactly as with `se-wiki-lint` today.
