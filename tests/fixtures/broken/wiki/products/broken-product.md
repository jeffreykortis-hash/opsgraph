---
id: product:broken-product
type: product
created: 2026-07-01
updated: 2026-07-01
confidence: low
visibility: team
aliases: [Alpha, Beta, Gamma, Delta, Epsilon, Zeta, Eta]
---

Fixture page exercising each validator failure mode by hand, one per
paragraph below. Not a real product.

## Claims

- Claim with no provenance comment at all. ^c-000001

- Claim citing a source that does not exist anywhere in raw/. ^c-000002
  <!-- src: raw/gong/does-not-exist.md#L1-L2 conf:low -->

> [!contradiction] 2026-07-01
> Self-referential contradiction, for testing invariant 5.
<!-- contradicts: c-000002 <-> c-000002 resolved:false -->
