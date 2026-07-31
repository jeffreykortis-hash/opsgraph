@AGENTS.md

## Claude Code specifics

This project's instructions live in `AGENTS.md` (imported above) so they stay
identical for Factory Droid, Claude Code, and anything else that reads this
repo. Everything below is Claude-Code-only and adds to, never overrides, that
file.

### What Claude Code does in this repo

Claude Code is the right tool for: bootstrapping the repo (`bootstrap.sh`),
running and debugging `scripts/project_graph.py`, hand-authoring the first
`## Claims` sections in phase 1, writing and reviewing Cypher in `queries/`,
and pushing to GitHub.

Claude Code is **not** the runner for the swarm itself. `raw/` collection,
parallel extraction, and the resolver/linker chain are Factory Mission work
(`.factory/missions/`) using Kimi K3 in the extraction tier, per
`docs/SPEC.md` §6. Two Claude-tier roles, `validator` and `synthesizer`, are
mirrored as Claude Code subagents in `.claude/agents/` so you can run them
directly here without Factory if you want to check a diff by hand.

### Before your first commit

```bash
python3 -m pip install -r requirements.txt --break-system-packages
python3 scripts/project_graph.py --strict     # must exit 0
```

Empty graph is correct on a fresh clone: nothing has `## Claims` yet.

### Pushing to GitHub

Run `./bootstrap.sh`. It git-inits (if needed), scans for literal API keys,
commits, creates the GitHub repo via `gh` if you have it authenticated, and
pushes. See the script header for flags. Do not push before the key scan is
clean, and do not add `wiki/` or `raw/` to a public remote unless you mean to
publish your actual corpus, not just the framework.

### Permissions

This repo runs `git`, `python3`, and `gh` from Claude Code's bash tool. If
you're prompted to allow a command, these three are the ones this workflow
needs; nothing here shells out further than that.
