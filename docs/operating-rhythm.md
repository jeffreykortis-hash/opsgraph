# Operating Rhythm

The framework only earns its keep if it runs on a cadence you don't have to think
about. This maps the missions onto a week.

## The week

| When | Mission | Time | You do | Output |
|---|---|---|---|---|
| Weekdays 06:30 | `daily-sweep` | ~15 min | Read brief, merge or reject PR | `briefs/{date}.md` |
| Mon 07:00 | `weekly-synthesis` | ~30 min | Work the contradiction queue | Synthesis page |
| Thu 09:00 | `pipeline-review` | ~10 min | Act on coverage gaps | Gap list |
| Fri, biweekly | `graph-lint` | ~20 min | Approve or reject fixes | Health report |
| On demand | `deep-dive` | varies | Scope it | Account/competitor dossier |

Your standing commitment is roughly ten minutes a morning and half an hour on
Monday. Everything else is on demand. If it needs more than that, the pipeline is
producing too much noise and the fix is a tighter extraction prompt, not more of
your attention.

## Daily: read the brief, merge the PR

The sweep runs before you're up. By the time you look, there's a brief and an
open PR.

The brief is one screen, ordered by consequence. The PR is the graph delta. Merge
it if the validator passed and the claims look right on a skim; reject it if
something is off, and the branch stays for inspection.

**Reject freely.** A rejected run costs a few dollars and no data, because `raw/`
already has the sources and re-extraction is cheap. A wrongly merged run puts a
bad claim in the corpus where it will be cited by a synthesis, quoted in a
customer conversation, and be genuinely hard to find later. The asymmetry is
steep and it runs against the instinct to keep the pipeline green.

If a validator `BLOCK` happens more than about once a week, something upstream
needs fixing. Read the failure report before rerunning; reruns of an unchanged
prompt against unchanged sources produce unchanged failures.

## Monday: work the contradiction queue

This is the one part of the rhythm that requires real thought, and it is where
most of the value is.

The graph surfaces contradictions instead of resolving them. Two claims disagree
about a competitor capability, a customer's stated priority, a roadmap date. For
each, one of three things is true:

1. **One claim is stale.** Add a `SUPERSEDES` edge. Cheap, common.
2. **Both are true in different scopes.** Preview versus GA, one region, one
   customer tier. Refine both claims to say so. This is the most common case with
   competitor capabilities, and the one most often gotten wrong by collapsing it
   into a single confident statement.
3. **Genuinely unresolved.** Leave it. Note what evidence would settle it. This
   is a research task, not a bookkeeping one, and it is often the most valuable
   output of the week.

Anything sitting unresolved past 14 days gets escalated by `graph-lint`, on the
theory that an unresolved contradiction you've stopped noticing is worse than one
you never found.

## Thursday: coverage against the graph

`queries/coverage-gaps.cypher` replaces the manual join in
`opportunity-coverage-audit`. Because coverage now lives in the same graph as
claims, the interesting version of the question becomes answerable:

> Which uncovered deals over $100k are at accounts where someone raised a
> competitive objection in the last 60 days?

That set is where a missing SA actually costs a deal, as opposed to where a
staffing table happens to have a blank cell. Alerts fire only on change. An
unchanged alert repeated weekly trains you to ignore alerts.

## Biweekly: lint

Same posture as `se-wiki-lint` today. Reports findings, proposes fixes, applies
nothing. You approve.

The check to watch is **thin confidence**: pages asserting high confidence on a
single source. Corpus gaps are visible and self-correcting. Corpus
overconfidence is invisible and compounds, because the confident-sounding claim
gets reused.

## Scheduling

Missions are headless, so cron or launchd is enough. Nothing here needs a server.

```bash
# crontab -e
30 6 * * 1-5  cd ~/opsgraph && /usr/local/bin/droid exec --mission \
                -f .factory/missions/daily-sweep.md \
                --worker-model "custom:kimi-k3" --worker-reasoning-effort high \
                --validator-model "claude-opus-4-8" --validator-reasoning-effort high \
                >> logs/daily-$(date +\%F).log 2>&1

0  7 * * 1    cd ~/opsgraph && /usr/local/bin/droid exec --mission \
                -f .factory/missions/weekly-synthesis.md >> logs/weekly.log 2>&1
```

Two prerequisites: Extra Usage must be enabled on the Factory account or missions
pause at the rate limit, and custom droids must be toggled on in `/settings`.

Rate limits pause a mission rather than cancelling it, so a paused run resumes
rather than restarting from zero. Check `logs/` before assuming a run failed.

## What not to automate

Some of the current manual flow should stay manual, and it's worth being explicit
about why rather than letting automation creep.

**The "any emphasis before I fan this out?" gate** in `se-wiki-ingest` exists
because you know things about a source that the source doesn't contain: that this
customer matters more than their ACV suggests, that this objection is the third
time this quarter. That judgement has no automated equivalent, and the daily
sweep deliberately doesn't try. For sources where framing matters, run the
existing single-source ingest by hand and let the sweep handle volume.

**Contradiction resolution.** See above. The pipeline flags. You decide.

**Anything customer-facing.** The synthesizer drafts. Nothing goes to a customer
without you reading it.
