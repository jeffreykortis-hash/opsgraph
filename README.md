# opsgraph

A knowledge graph over your working corpus, built and maintained by an agent swarm,
running on a cadence you don't have to think about.

Meeting notes, email, GitHub activity, vendor release notes, web research, and
warehouse data go in. A typed, queryable, fully-sourced graph comes out. Markdown
stays the source of truth; the graph is a derived index you can delete and rebuild
in seconds.

Runs on [Factory](https://factory.ai) Missions with Kimi K3 in the extraction tier
and Claude in the validation and synthesis tiers.

---

## Why

An SE wiki of markdown pages and `[[wikilinks]]` works until it doesn't. Three
things break at scale:

- **Ingest is serial.** One source at a time. Sources arrive faster than they get
  filed, so the wiki trails reality.
- **Claims live inside prose.** Contradiction detection depends on someone
  remembering both pages.
- **One hop only.** "Which open deals over $100k are at accounts where someone
  raised the Genie objection in the last 60 days, and what did we say back" is not
  a question a wiki can answer.

opsgraph fixes all three without replacing the wiki. It makes **claims** the unit
of knowledge instead of pages, attaches mandatory provenance to every one, and
projects a real graph you can traverse.

## How it works

```
sources ──▶ raw/ ──▶ staging/ ──▶ wiki/ ──▶ PR ──▶ graph/ ──▶ queries
         collect   extract    resolve+  validate  project   briefs
         (par)     (par)      link                          alerts
                              (serial)
```

Collection and extraction fan out in parallel. Resolution and linking are
deliberately serial, because parallel writers to a wikilink graph produce broken
cross-references and duplicate entities. A validator on a **different model
family** than the extractors gates the PR. A human merges.

Projection is deterministic with no model in the loop, so the same markdown always
yields the same graph.

## Quickstart

**Using Claude Code?**
- **No repo yet, nothing committed.** Read
  [CLAUDE_CODE_FIRST_RUN.md](CLAUDE_CODE_FIRST_RUN.md) and paste its prompt.
  It drives straight through to a pushed GitHub repo.
- **Wiring this onto an existing wiki, or repo already exists.** Read
  [CLAUDE_CODE_START.md](CLAUDE_CODE_START.md) instead. It checks what's
  already there before touching anything.

Either way it verifies the environment and runs the projector first. Skip to
"The swarm" below for context on what it's setting up.

**Prerequisites**: Factory Droid CLI, Python 3.10+, a Moonshot Developer API key
from [platform.moonshot.ai](https://platform.moonshot.ai) (needs a minimum top-up
before keys work), and an Anthropic key or Factory-managed Claude access.

```bash
git clone <your-fork> opsgraph && cd opsgraph
pip install -r requirements.txt
export MOONSHOT_API_KEY=sk-...
```

**1. Wire up Kimi K3.** Copy the `customModels` entries from
`.factory/settings.json` into `~/.factory/settings.json`. Then:

```bash
droid            # /settings -> toggle Custom Droids -> restart
                 # /model    -> note the exact "custom:..." reference strings
```

**2. Verify the tool loop.** This is not optional. K3 requires the harness to
round-trip `reasoning_content`, and some proxies strip it:

```bash
droid exec -m "custom:kimi-k3" \
  "List files in ./scripts, then read the smallest one and name its entry point."
```

A clean multi-step tool loop means reasoning is round-tripping. Repeated or
forgotten tool calls mean it isn't; see [SPEC §6.4](docs/SPEC.md).

Droid derives the `custom:` reference string itself, so if `/model` shows
something other than `custom:kimi-k3` and `custom:kimi-k3-fast`, reconcile the
`model:` lines in `.factory/droids/*.md` to match.

**3. Project your existing corpus.**

```bash
python3 scripts/project_graph.py --strict
python3 scripts/query.py "MATCH (c:Claim) RETURN count(c)"
```

Empty graph is expected on first run: nothing has `## Claims` sections yet. Add
them to ten high-value pages by hand before automating anything. Doing this
manually first is what surfaces schema problems while they're still cheap to fix.

**4. Run one mission.**

```bash
droid exec --mission -f .factory/missions/daily-sweep.md \
  --worker-model "custom:kimi-k3" --worker-reasoning-effort high \
  --validator-model "claude-opus-4-8" --validator-reasoning-effort high
```

Missions need Extra Usage enabled on the Factory account, or they pause at the
rate limit.

## Read this before ingesting customer data

The pipeline can ingest call transcripts and customer email. Routing extraction to
Kimi means sending that content to Moonshot AI under their terms. BYOK keeps your
API key local; it does nothing about where prompt content goes.

[SPEC §7](docs/SPEC.md) lays out three postures. The default recommendation is
sensitivity-based routing: public and internal sources to K3, customer content to
Claude or a self-hosted K3, restricted content excluded entirely. The lowest-risk
way to start is public sources only, which also happens to be the highest-volume
and most token-hungry tier, so most of the cost advantage is there anyway.

Have the vendor-data-flow conversation before the first customer transcript, not
after.

## Docs

| Doc | What's in it |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | Architecture, pipeline stages, swarm topology, model routing, data boundary, cost model, failure modes, build order |
| [docs/BUILD_SPEC.md](docs/BUILD_SPEC.md) | Task list for Claude Code: tests, CI, and small tools, with a Definition of Done for each. What to build in code, as opposed to what stays a droid prompt |
| [docs/graph-schema.md](docs/graph-schema.md) | Node and edge types, invariants, frontmatter contract, claim syntax, example queries |
| [docs/operating-rhythm.md](docs/operating-rhythm.md) | The weekly cadence, scheduling, what not to automate |
| [AGENTS.md](AGENTS.md) | Repository instructions for Factory and other agents |

## Layout

```
raw/          Immutable collected sources. Append only.
wiki/         Markdown pages. Source of truth. Serial writes.
schema/       graph.cypher (DDL), entities.json (canonical registry)
graph/        Projected Kuzu DB + JSONL. Gitignored, rebuildable.
queries/      Saved Cypher.
scripts/      project_graph.py, query.py. Deterministic, no models.
.factory/     6 droids, 3 missions, BYOK config. The swarm, run by Factory.
.claude/      2 subagents (validator, synthesizer). Same Claude-tier roles,
              runnable directly in Claude Code without Factory.
docs/         Specs.
bootstrap.sh          git init, secret scan, commit, optional GitHub push.
CLAUDE_CODE_START.md  Copy-paste kickoff prompt for Claude Code.
AGENTS.md             Repository instructions. Single source; CLAUDE.md imports it.
CLAUDE.md             Thin import of AGENTS.md + Claude-Code-specific notes.
```

## The swarm

| Droid | Model | Effort | Parallel | Writes |
|---|---|---|---|---|
| `collector` | Kimi K3 | low | yes | `raw/` |
| `extractor` | Kimi K3 | high | yes | `staging/` |
| `resolver` | Kimi K3 | high | **no** | `schema/entities.json` |
| `linker` | Kimi K3 | high | **no** | `wiki/` |
| `validator` | Claude Opus | high | n/a | report only |
| `synthesizer` | Claude Opus | high | n/a | briefs, synthesis |

Kimi K3 handles the extraction tier because it's a 1M-context, natively
multimodal, strong-at-MCP-tool-loops model at roughly a fifth of frontier Claude
pricing, and extraction is a high-volume, input-heavy, tool-heavy workload. The
1M window means a two-hour transcript plus the entity registry plus prior claims
fits in one pass, which eliminates the duplicate-and-contradictory-claim problem
that chunked extraction always has. Native vision means decks and diagrams need
no OCR stage.

The validator stays on a different model family on purpose. A validator sharing
an extractor's weights shares its systematic errors, and those are exactly the
failures worth catching. Don't unify the models to simplify the config.

Rough cost: **~$3.50/day** for the daily rhythm, dominated by output tokens.
See [SPEC §9](docs/SPEC.md).

## Build order

Don't build phase 4 before phase 1 has run for a week.

1. **Projection.** No swarm. Hand-write `## Claims` on ten pages. Get the graph queryable.
2. **One collector, one extractor.** Public web only. Tune extraction until claims are clean.
3. **Validator and PR flow.** Now the loop is safe to automate.
4. **Mission.** Wrap 2–3 in `daily-sweep`. Three workers, not six. Watch it a week.
5. **More sources.** One at a time, sensitivity decided before each collector is written.
6. **Synthesis and alerting.**

## Sharing this

The repo is designed to be forkable. To hand it to a teammate or publish it:

1. Confirm `.gitignore` is covering `graph/`, `staging/`, `briefs/`,
   `.factory/settings.local.json`, and `.env`.
2. Run `./bootstrap.sh` before your first push. It scans for literal keys and
   refuses to commit if it finds one; still eyeball `.factory/settings.json`
   yourself, since a scanner only catches patterns it knows to look for.
3. Decide whether `raw/` and `wiki/` ship with it. For an external fork they
   almost certainly should not. Ship the framework, not the corpus.
4. Pin `requirements.txt` to versions you've actually run.
5. Point `CLAUDE.md` at whatever wiki conventions the fork uses. It's referenced
   by the linker droid and is repo-specific.

A teammate forking this gets the droids, missions, schema, scripts, and specs, and
starts at phase 1 with their own corpus.

## Status

Draft, v0.1. Specced and scaffolded, not yet run end to end. The projector is
tested against fixtures including deliberate invariant violations; the droids and
missions are written but unproven. Expect the schema to change during phase 1,
which is precisely why phase 1 comes first.
