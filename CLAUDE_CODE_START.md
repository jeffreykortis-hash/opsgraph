# Claude Code kickoff prompt

Paste this as your first message to Claude Code from inside the `opsgraph/`
folder. It gets the repo verified, committed, and pushed, then hands you back
a phase-1 plan grounded in your actual wiki, not this scaffold's fixtures.

---

```
Read CLAUDE.md, then AGENTS.md, then docs/SPEC.md sections 1-5 and 11. Then do
the following in order, stopping to report between each numbered step rather
than running ahead:

1. Verify the environment: python3 --version, and whether pyyaml and kuzu are
   importable. If either is missing, run
   `pip install -r requirements.txt --break-system-packages` and confirm.

2. Run `python3 scripts/project_graph.py --strict` and show me the output.
   On a fresh clone this should report an empty graph (0 claims) and exit 0.
   If it reports invariant violations or a non-zero exit, stop and show me
   the problem list before doing anything else.

3. Check whether this folder already has a `wiki/` and `raw/` from an existing
   knowledge base (mine, or a team's). Tell me what you find:
     - If neither exists: this is a fresh scaffold. Say so and move to step 5.
     - If `wiki/` exists but has no `## Claims` sections anywhere: this is an
       existing markdown corpus not yet wired to opsgraph. List the wiki page
       types you find (accounts, products, concepts, etc.) and how many pages
       of each, so we can pick which ones become the phase-1 pilot.
     - If `## Claims` sections already exist somewhere: tell me how many
       claims currently project, and whether project_graph.py --strict is
       clean against them.

4. Run the git and secret-scan check without pushing yet:
   `./bootstrap.sh`
   Show me the commit it made (or "nothing to commit" if already committed).
   If the secret scan blocks on something, show me exactly what it flagged
   and where, and wait for me before touching it.

5. Ask me: do I want to push this to GitHub now, and if so, what repo name,
   public or private, and personal or under an org. Don't run
   `./bootstrap.sh --push` until I answer.

6. Once pushed, or once I say to skip pushing for now, propose a phase-1 plan:
   which 10 existing wiki pages (or, if none exist yet, which 10 pages you'd
   draft from a source I'll point you at) get `## Claims` sections added by
   hand first, per docs/SPEC.md Build Order phase 1. Use the exact claim
   syntax in docs/graph-schema.md, including the provenance HTML comment.
   Don't write them yet. Show me the list and wait for my go-ahead on each
   page before editing it, per AGENTS.md's rule against inventing facts.

Throughout: never edit anything under raw/ once written, never commit if the
secret scan fails, and if you're about to guess at a fact rather than cite it
from something I've given you, stop and ask instead of writing it down.
```

---

## Notes on using this

- If you're pointing Claude Code at a **real wiki** (the SE wiki, or any other
  existing markdown corpus), copy this repo's `.factory/`, `docs/`,
  `schema/`, `scripts/`, `queries/`, `AGENTS.md`, and `CLAUDE.md` into that
  repo rather than the other way around. The graph is meant to sit on top of
  your existing corpus, not replace it. See README.md's "Sharing this" section.
- If this is a fresh scaffold with no corpus yet, Claude Code will tell you so
  at step 3 and phase 1 becomes "draft 10 pages from scratch" rather than
  "instrument 10 existing pages." Point it at whatever your first real source
  is (a Gong transcript, a set of release notes, whatever you have on hand)
  and let it draft the pages before adding claims, so the claims have
  something real to cite.
- Step 6 deliberately stops before writing anything. The most expensive
  mistake this framework can make is a confident, well-formatted claim that
  isn't actually true, and that mistake is cheapest to prevent by reviewing
  the list of *what* before reviewing the prose of each page.
