# Claude Code first-run prompt (no repo yet)

Use this instead of `CLAUDE_CODE_START.md` when nothing exists yet: no `.git`,
no GitHub repo, just this `opsgraph/` folder sitting on disk from download or
copy. It assumes a fresh scaffold, not an existing wiki, and drives straight
through to a pushed repo instead of stopping at each gate.

If you're instead pointing this at an existing wiki or corpus, use
`CLAUDE_CODE_START.md`, which handles that detection step, this one skips it.

## Prerequisites, once, before you open Claude Code

- `gh auth login` if you haven't already (`gh auth status` to check).
- Decide, even roughly: repo name, public or private, personal account or an
  org. The prompt below asks, but knowing your answer speeds things up.

## The prompt

Paste this as your first message to Claude Code from inside the `opsgraph/`
folder:

```
This is a fresh opsgraph scaffold. Nothing is committed yet, and there's no
GitHub repo yet. Read CLAUDE.md, then AGENTS.md, then docs/SPEC.md sections
1-5 and 11. Then:

1. Confirm this really is a fresh scaffold: check for a .git directory
   (shouldn't exist) and whether wiki/ or raw/ have any content beyond what's
   already in this repo (they shouldn't). If either check surprises you, stop
   and tell me instead of proceeding. That means this isn't actually day
   zero and I should be using the other prompt.

2. Verify the environment: python3 --version, and confirm pyyaml and kuzu
   import. If either fails, run
   `pip install -r requirements.txt --break-system-packages` and confirm again.

3. Run `python3 scripts/project_graph.py --strict`. On a true fresh scaffold
   this should report an empty graph and exit 0. Show me the output. If it's
   not clean, stop here and show me the problem list.

4. Ask me three things before doing anything that touches git or GitHub:
     - What should the repo be called?
     - Public or private?
     - Push to my personal account or an org? If an org, which one?
   Wait for my answers.

5. Run `./bootstrap.sh --push <name> [--private] [--org <org>]` using my
   answers. Show me the full output, including the secret scan result. If the
   secret scan blocks on something, show me exactly what and where, and wait
   for me rather than trying to work around it.

6. Once pushed, confirm the repo URL and that the visibility matches what I
   asked for by checking it, don't just assume the flag worked.

7. Tell me what phase 1 looks like next per docs/SPEC.md's Build Order, and
   mention that docs/BUILD_SPEC.md has a concrete, testable task list (tests,
   CI, small tools) we could do first if I'd rather harden the scaffold
   before touching real content. Ask which I want to do first, and if it's
   real content, ask what my first source is going to be (a transcript, a
   set of release notes, whatever I have on hand) so we draft from something
   real rather than placeholders.

Throughout: never invent a repo name, visibility, or org if I haven't told
you; never skip the secret scan; never edit anything under raw/ once it
exists, since nothing does yet but that rule starts now.
```

## Why this one skips straight to pushing

The wiki-detection and "list what would get touched" steps in
`CLAUDE_CODE_START.md` exist because editing someone's real corpus is the
expensive mistake to avoid. On a true fresh scaffold there's no corpus yet to
protect, so the only things worth confirming before acting are the three
questions in step 4, which are about *where this becomes public*, not *what
gets changed*. Everything after the push is identical between the two
prompts.
