# opsgraph: Technical Specification

Version 0.1 · Status: draft for review · Owner: Jeff Kortis

---

## 1. Problem

The SE wiki works, but it has three structural limits:

1. **Ingest is manual and serial.** One source at a time, human-gated at two points. Good for nuance, bad for volume. Granola notes, email threads, GitHub activity, and vendor release notes arrive faster than they get filed, so the wiki trails reality by days or weeks.
2. **Claims live inside prose.** A page says a thing. Another page says a conflicting thing. Finding that requires reading both pages. Contradiction detection is a human act of recall, which means it scales with attention, not with corpus size.
3. **No multi-hop query.** `[[wikilinks]]` give one hop. Questions like "which open deals over $100k involve an account where someone raised the Genie objection in the last 60 days, and what did we say back" require traversal the wiki cannot do.

opsgraph fixes all three without throwing away the wiki.

## 2. Design principles

**Markdown is the source of truth. The graph is derived.**
Every node and edge is projected from committed markdown. The graph database is a rebuildable index, deletable at any time with no data loss. This keeps the corpus human-readable, diffable, reviewable in a PR, and outlives any tooling choice made here.

**Claims are first-class.**
The unit of knowledge is not the page. It is the atomic claim, with provenance attached. Contradiction detection becomes a Cypher query instead of an act of memory.

**Provenance is mandatory, not decorative.**
A claim with no source is a lint failure that blocks the merge. The pipeline may not invent, infer, or interpolate facts into the graph. Synthesis is allowed, but synthesis nodes are typed differently and must cite the claims they derive from.

**Humans gate writes, not reads.**
The swarm may read anything it has access to and may propose anything. It commits to a branch. A human merges. This preserves the two approval gates that make the current ingest flow trustworthy, while removing the serialization that makes it slow.

**Raw is immutable.**
Carried over from `se-wiki-ingest` and non-negotiable. Collectors append to `raw/`. Nothing rewrites it. Re-extraction against improved prompts must be possible at any time, which is only true if the inputs are preserved byte-for-byte.

## 3. Architecture

```
                       SOURCES
  Granola   Gmail   GitHub   Web   Sigma/Snowflake   Slack
     │         │       │       │          │            │
     └─────────┴───────┴───┬───┴──────────┴────────────┘
                           │  collectors (parallel, N)
                           ▼
                    raw/  ── immutable, content-hashed, git-tracked
                           │
                           │  extractors (parallel, N)
                           ▼
                 staging/*.jsonl  ── candidate claims + entity mentions
                           │
                           │  resolver → linker  (serial, single writer)
                           ▼
                    wiki/  ── markdown pages, frontmatter, [[wikilinks]]
                           │
                           │  validator (cross-family model)
                           ▼
                    git branch → PR → human merge
                           │
                           │  scripts/project_graph.py  (deterministic)
                           ▼
                 graph/opsgraph.kz  ── Kuzu, rebuildable index
                           │
                           ▼
                 queries, synthesis, briefs, alerts
```

Four properties worth noting:

- The only writer to `wiki/` is the resolver→linker chain, and it is deliberately serial. Parallel writers to a wikilink graph produce broken cross-references and duplicate entities. Fan out on collection and extraction, which are read-only and embarrassingly parallel. Converge before writing.
- Projection is deterministic and has no model in the loop. Same markdown in, same graph out, always. If projection needed a model, the graph would stop being reproducible.
- The validator runs *before* the PR, so review time is spent on judgement calls rather than schema violations.
- Nothing in the diagram requires a running server. Kuzu is embedded; the whole system is a git repo plus a file.

## 4. Pipeline stages

### 4.1 Collect

One collector per source system, run in parallel. Each collector:

- Pulls new items since its last watermark (stored in `.opsgraph/watermarks.json`).
- Computes `sha256` of the normalized content. If the hash already exists in `raw/`, skip. This makes collection idempotent and safe to re-run.
- Writes `raw/{source_type}/{YYYY-MM-DD}__{slug}__{hash8}.md` with a frontmatter block carrying `source_type`, `source_id`, `captured_at`, `origin_url`, `participants`, `sensitivity`.
- Never summarizes, never edits, never drops sections. A collector that summarizes has destroyed the ability to re-extract.

`sensitivity` is set at collection time, not later, and drives routing (§7). Values: `public`, `internal`, `customer`, `restricted`.

### 4.2 Extract

One extractor invocation per raw source, run in parallel. Input: one raw file plus the current canonical entity registry (`schema/entities.json`). Output: one JSONL file in `staging/` with two record kinds.

```jsonl
{"kind":"claim","text":"Databricks AI/BI cannot write back to the warehouse.","subject":"product:databricks-aibi","predicate":"lacks_capability","object":"concept:write-back","confidence":"high","span":"L142-L149","asserted_at":"2026-07-22"}
{"kind":"mention","entity_type":"account","surface":"Acme Corp","candidate_id":"account:acme-corp","span":"L12"}
```

Rules:

- One claim per assertion. If a sentence contains three assertions, emit three claims.
- `span` is required and must point into the raw file. This is what makes provenance auditable rather than assumed.
- Claims must be verifiable against the span. No inference chains, no "this implies."
- If the extractor cannot map a mention to a `candidate_id`, it emits `candidate_id: null` and the resolver handles it. Guessing an ID creates silent entity duplication, which is the single most expensive failure mode in this system.

### 4.3 Resolve

Serial. Single writer. Takes all `staging/*.jsonl`, deduplicates entities, and updates `schema/entities.json`.

- Exact match on canonical ID wins.
- Alias match against the entity's `aliases` list wins.
- Fuzzy match above threshold produces a *proposal*, written to `staging/resolution-review.md`, and is **not** auto-applied. Auto-merging fuzzy matches will eventually merge two real accounts with similar names, and unmerging is far harder than merging.
- Unmatched mentions create new entity stubs with `confidence: low`.

### 4.4 Link

Serial. Converts resolved claims into markdown page edits and wikilinks. Follows the existing wiki conventions exactly: preserve structure, append to `Sources`, update `updated` frontmatter, update `Related pages`, insert `> [!contradiction]` callouts rather than overwriting.

New in opsgraph: each claim is written as a list item under a `## Claims` section with an inline provenance ref:

```markdown
## Claims

- Databricks AI/BI cannot write back to the warehouse. ^c-8f2a1b
  <!-- src: raw/gong/2026-07-22__acme-tech-eval__8f2a1b.md#L142-L149 conf:high -->
```

The `^c-xxxxxx` block ref is the claim's stable node ID. The HTML comment carries provenance without cluttering rendered output. Both are machine-parsed by the projector and invisible in a rendered wiki.

### 4.5 Validate

Runs against the diff, not the whole corpus. Blocking checks:

| Check | Rule | Failure |
|---|---|---|
| Provenance | Every claim has a resolvable `src:` span | block |
| Span integrity | Cited line range exists in the raw file and contains the claim's substance | block |
| Schema | Node/edge types are in `schema/graph.cypher` | block |
| Entity explosion | New entity stubs in one run ≤ 15 | block |
| Fan-out | Pages touched in one run ≤ 20 (carried from `se-wiki-ingest`) | block |
| Sensitivity | No `customer`/`restricted` content in a page whose `visibility` is `team` | block |
| Contradiction | New claim conflicts with existing claim on same subject+predicate | flag, don't block |
| Orphan | New page has zero inbound wikilinks | flag |
| Voice | No em-dashes, no corporate register in wiki prose | flag |

The validator runs on a **different model family** than the extractors. This is deliberate and is the main reason the model routing in §6 looks the way it does. A validator that shares an extractor's weights shares its systematic errors, and the checks most worth running are exactly the ones a model cannot catch in its own output.

### 4.6 Project

`scripts/project_graph.py`. No model. Parses frontmatter, `## Claims` blocks, wikilinks, and provenance comments into node/edge JSONL, then loads Kuzu. Runs in seconds on a corpus of thousands of pages. Safe to delete `graph/` and rebuild at any time.

### 4.7 Synthesize

Reads the graph, writes human-facing output: the daily brief, the weekly synthesis page, coverage alerts. Synthesis output is typed `Synthesis` and must carry `DERIVED_FROM` edges to the claims it rests on, so any assertion in a brief can be traced back to a line in a transcript in two hops.

## 5. Swarm topology

Factory Missions gives an orchestrator/worker/validator split with per-role model selection, which maps onto the pipeline directly.

| Role | Count | Stage | Parallel | Writes |
|---|---|---|---|---|
| Orchestrator | 1 | plan, dispatch, converge | n/a | mission log |
| Collector | 1 per source | 4.1 | yes | `raw/` (append only) |
| Extractor | 1 per raw file | 4.2 | yes | `staging/` |
| Resolver | 1 | 4.3 | **no** | `schema/entities.json` |
| Linker | 1 | 4.4 | **no** | `wiki/` |
| Validator | 1 | 4.5 | n/a | report only |
| Synthesizer | 1 | 4.7 | n/a | `wiki/synthesis/`, briefs |

Concurrency is capped at 6 workers by default. The bound is not model throughput, it is API rate limits plus the practical reality that a failed 20-worker fan-out is much harder to debug than a failed 6-worker one. Raise it once a mission has run clean for a week.

Mission runs happen on a branch named `opsgraph/{date}-{mission}`. Missions pause rather than cancel on rate limits, so a partial run resumes rather than restarting.

## 6. Model routing

### 6.1 Why Kimi K3 for the collector and extractor tier

Not because it is the highest-scoring model available. Because the extraction tier's specific demands line up with what K3 is unusually good at, and it costs a fraction of a frontier Claude model on a workload that is overwhelmingly input tokens.

- **Tool-calling accuracy under MCP.** The extraction and collection tiers are almost entirely MCP tool loops against Granola, Gmail, GitHub, and Sigma. K3 posts the strongest MCPMark-Verified score in Moonshot's own comparison table (94.5) and is competitive on MCP-Atlas and Toolathlon. Whatever the usual caveats about self-reported benchmarks, tool-loop reliability is the binding constraint on this tier and it is where K3 is strongest relative to its price.
- **1M-token context.** A two-hour Gong transcript plus the current entity registry plus the existing claim set for that account fits in a single extraction pass. Chunked extraction is the main source of duplicate and contradictory claims, because each chunk cannot see what the others found. Single-pass extraction eliminates that class of bug outright.
- **Native vision.** QBR decks, architecture diagrams, dashboard screenshots, and whiteboard photos go in directly. No OCR stage, no separate captioning model, no lossy pre-processing step in front of the extractor.
- **Search and browse.** For the web-research collector: BrowseComp 91.2 and DeepSearchQA F1 95.0, again strong for the price.
- **Cost.** $3 / $15 per M tokens, with cache hits at $0.30/M. Extraction is input-heavy and the system prompt plus entity registry is identical across every extractor invocation in a run, so cache hit rates should be high. That is the single biggest cost lever in the whole system (§9).

### 6.2 Why not K3 everywhere

The validator and synthesizer stay on Claude, for two different reasons.

The **validator** needs to be a different model family than the extractors, per §4.5. Cross-family validation is the only cheap way to catch systematic extraction error. Using K3 to validate K3's extractions would produce a validator that agrees with its own blind spots.

The **synthesizer** writes prose that goes out under your name and is governed by `jeff-writing-style`. Voice adherence is a place to spend money, and it is not a place where an extra $12/M matters, because synthesis is a handful of calls per week against a few thousand tokens each.

### 6.3 Assignment

| Role | Model | Reasoning effort | Rationale |
|---|---|---|---|
| Orchestrator | `claude-opus-4-8` | high | Plan quality dominates mission outcome |
| Collector | `kimi-k3` | low | Mechanical tool loops; effort is wasted spend here |
| Extractor | `kimi-k3` | high | Claim decomposition is the hardest judgement in the pipeline |
| Resolver | `kimi-k3` | high | Entity ambiguity is subtle and expensive to get wrong |
| Linker | `kimi-k3` | high | Must respect existing page structure precisely |
| Validator | `claude-opus-4-8` | high | Cross-family check; blocking authority |
| Synthesizer | `claude-opus-4-8` | high | Voice-governed output |

K3 has no "off" or "medium". It is always thinking, and accepts `low`, `high`, `max` only, defaulting to `max`. Explicitly set `low` on collectors. Leaving the default in place means paying `max` reasoning to make an API call that needed none, across every collector invocation of every run.

`max` is reserved for the extractor when a source is genuinely hard: a rambling three-hour call, a dense technical release note, a deck with material only in the diagrams. Set it per-invocation, not globally.

### 6.4 Integration constraints

These are the things that will actually break the build. All of them are load-bearing.

**Preserved thinking history.** K3 was trained in preserved-thinking-history mode. Multi-turn conversations and tool loops require the complete assistant message to be passed back into `messages` verbatim, including `reasoning_content` and `tool_calls`, not just `content`. Some third-party proxies and shims strip reasoning fields for compatibility, there is a known class of `tool-thinking-strip` transformer that does exactly this. If tool loops degrade after two or three turns, this is the first thing to check.

Verify before committing to a mission:

```bash
droid exec -m "custom:kimi-k3-extractor" \
  "List the files in ./raw, then read the newest one and tell me its source_type."
```

A clean multi-step tool loop means reasoning is being round-tripped. Degradation into repeated or forgotten tool calls means it is not.

**Two separate Kimi consoles.** The Developer API (`api.moonshot.ai`) and the Coding Plan (`api.kimi.com/coding`) are separate products with separate billing, and keys are not interchangeable. The Coding Plan's OpenAI-compatible endpoint is additionally gated behind a User-Agent allowlist of approved coding agents, so a non-allowlisted client gets a 403. Use the Developer API with the Anthropic-compatible surface (`/anthropic`), which is the documented path for third-party clients and needs no allowlist. Developer API keys require a minimum account top-up before they work at all.

**Context compaction beats a full 1M window.** In Moonshot's own BrowseComp evaluation, compaction triggered at 300K scored *higher* than running the full 1M context with no management (91.2 vs 90.4). Do not naively fill the window. Set compaction around 300K and treat the remaining 700K as headroom for outliers, not as working space.

**`maxInputTokens` is undocumented in Factory BYOK.** Droid clearly maintains internal context limits for managed models, but the custom-model schema documents `maxOutputTokens` only. Do not rely on Droid inferring K3's 1M input window. Manage extraction input size in the extractor prompt and via compaction settings instead of assuming the harness will.

**Factory specifics.** Custom droids are behind an experimental toggle: `/settings` → Custom Droids → restart the CLI. Missions require Extra Usage enabled on the account, or they pause mid-run at the rate limit. `~/.factory/settings.json` with camelCase `customModels` is current; `~/.factory/config.json` with snake_case still works but is documented as legacy, use the former.

## 7. Data boundary

This matters more than any other section in the spec, and it is a governance decision rather than a technical one.

The pipeline ingests Gong transcripts, customer email, and account intelligence. Routing extraction to Kimi means sending that content to Moonshot AI, a Chinese provider, under their terms. BYOK keeps your *API key* local, Factory is explicit that keys are not uploaded to its servers, but it does nothing about where the *prompt content* goes. Every token an extractor reads is transmitted to whoever serves the model.

Given Sigma runs DataGrail and Drata, there is almost certainly an existing policy that governs this, and it is worth a conversation with whoever owns vendor data flow before this pipeline touches a customer transcript. Not because the answer is necessarily no, but because "we shipped an agent swarm that ships call recordings to a third-party inference provider" is a bad thing to discover after the fact.

Three viable postures. Pick one deliberately.

**A. Sensitivity-routed (recommended default).** Route by the `sensitivity` field set at collection time.

| Sensitivity | Content | Extractor |
|---|---|---|
| `public` | Vendor release notes, docs, analyst reports, public GitHub | Kimi K3 |
| `internal` | Sigma roadmap, internal Slack, team notes | Kimi K3 (policy permitting) |
| `customer` | Gong transcripts, customer email, account notes | Claude, or self-hosted |
| `restricted` | Anything legal, HR, or contractual | Excluded entirely |

This captures most of the cost advantage, because public web research is the highest-volume and most token-hungry tier, while keeping customer voice inside an existing approved vendor relationship.

**B. Self-hosted K3.** The weights are open under the Kimi K3 License and run on vLLM, SGLang, or TokenSpeed. A 2.8T MoE at MXFP4 is a serious hardware commitment, but it removes the third-party boundary entirely and makes the sensitivity question moot. Worth pricing if this pipeline becomes team infrastructure rather than a personal tool.

**C. Public-sources-only v1.** Ship the pipeline against release notes, docs, GitHub, and web research alone. No customer data. Prove the graph earns its keep, then extend it with the governance conversation already resolved. This is the lowest-friction path to a working system and the one I would actually start with.

Independent of which posture you pick: run a redaction pass on `customer` sources before extraction, keep `restricted` out of `raw/` entirely rather than filtering it downstream, and make the sensitivity check in §4.5 blocking rather than advisory. A filter that only runs late will eventually not run.

## 8. Operating rhythm

Detail in [operating-rhythm.md](operating-rhythm.md). Summary:

| Cadence | Mission | Wall time | Output |
|---|---|---|---|
| Daily, 06:30 | `daily-sweep` | ~15 min | Brief; new claims staged |
| Weekly, Mon 07:00 | `weekly-synthesis` | ~30 min | Synthesis page; contradiction queue |
| Weekly, Thu | `pipeline-review` | ~10 min | Coverage gaps against the graph |
| Biweekly, Fri | `graph-lint` | ~20 min | Health report, no auto-fix |
| On demand | `deep-dive` | varies | Account or competitor dossier |

Each mission wraps skills you already have rather than replacing them. `daily-market-intel-brief` becomes the public-web collector plus synthesizer. `gong-call-review` becomes the Gong collector plus an extractor with a call-specific prompt. `opportunity-coverage-audit` becomes a Cypher query against projected `Opportunity` and `Person` nodes instead of a two-source join done by hand. `se-wiki-lint` becomes `graph-lint`, with the orphan and staleness checks expressed as traversals.

## 9. Cost model

Rough order-of-magnitude for the daily sweep. Calibrate against real numbers after the first week; these are estimates for sizing, not a quote.

Assume 40 sources/day, averaging 12K input tokens each, 2K output.

| Line | Tokens | Rate | Cost |
|---|---|---|---|
| Extraction input, cache miss (~30%) | 144K | $3.00/M | $0.43 |
| Extraction input, cache hit (~70%) | 336K | $0.30/M | $0.10 |
| Extraction output | 80K | $15.00/M | $1.20 |
| Collector overhead (effort `low`) | ~60K | mixed | ~$0.30 |
| Validator + synthesizer (Claude) | ~40K | n/a | ~$1.50 |
| **Daily total** | | | **~$3.50** |

Call it $70–110/month for the daily rhythm, plus Factory usage. Two observations:

Output tokens dominate extraction spend at a 5× rate multiple, so the highest-leverage optimization is a tight output schema. Verbose claim text is the expensive failure mode, not large inputs.

Cache hit rate is the second lever. Keep the extractor system prompt and entity registry byte-identical across a run so they cache, and put the variable content last in the prompt. A run that reorders the prompt per invocation forfeits the entire 10× cache discount.

## 10. Failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Entity duplication | `account:acme` and `account:acme-corp` both exist | Fuzzy matches propose, never auto-merge; entity-explosion cap blocks the run |
| Claim inflation | Graph grows, signal does not | Dedupe on subject+predicate+object at resolve; monitor claims-per-source as a ratio |
| Provenance drift | `src:` spans point at shifted line numbers | `raw/` immutability makes spans permanent; span-integrity check is blocking |
| Reasoning stripped | Tool loops degrade after 2–3 turns | §6.4 verification before every mission change |
| Parallel write corruption | Broken wikilinks, half-written pages | Resolver and linker are serial by design; never parallelize them |
| Silent model swap | Output quality changes with no code change | Pin model IDs in droid frontmatter; log the resolved model per mission run |
| Runaway spend | Surprise bill | Factory rate limits pause missions; set a Moonshot spend cap; cap workers at 6 |
| Corpus rot | Stale claims presented as current | `asserted_at` on every claim; `graph-lint` flags claims older than 90 days on volatile subjects |

## 11. Build order

Each phase ships something usable on its own. Do not build phase 3 before phase 1 has run for a week.

**Phase 1. Projection.** No swarm, no new sources. Write `project_graph.py` against the existing wiki. Add `## Claims` sections to ten high-value pages by hand. Get the graph queryable. This validates the schema against real content before any agent depends on it, and it is the phase most likely to change the schema.

**Phase 2. One collector, one extractor.** Pick the public web-research path, since it has no data-boundary question. Run it manually with `droid exec`. Tune the extraction prompt until claim quality is good. Do not proceed until claims are clean; every downstream stage inherits extraction quality.

**Phase 3. Validator and PR flow.** Add the blocking checks and the branch/PR mechanics. Now the loop is safe to automate.

**Phase 4. Mission.** Wrap phases 2–3 in `daily-sweep`. Fan out to 3 workers, not 6. Watch it for a week.

**Phase 5. Additional sources.** Granola, GitHub, Gmail, one at a time, each with the sensitivity decision made explicitly before the collector is written.

**Phase 6. Synthesis and alerting.** Graph-driven briefs, coverage alerts, contradiction queue.

## 12. Open questions

1. Graph store: Kuzu is specced for embedded, zero-infra, single-file operation. If the wiki becomes genuinely multi-user, Neo4j with a shared server is the upgrade path and the Cypher is largely portable. Decide before phase 4, because it affects the projector's write path.
2. Slack: high signal, high noise, and a real consent question about ingesting colleagues' messages into a durable graph. Deferred past phase 5 deliberately.
3. Does the SE team share one graph, or does each SE run their own and periodically merge? Affects entity ID namespacing, and retrofitting namespaces is painful.
4. Retention. Nothing in this spec deletes anything. That is fine at gigabyte scale and a liability at some point past it.
