#!/usr/bin/env bash
# bootstrap.sh: get opsgraph from a local folder into a GitHub repo, safely.
#
# What it does, in order:
#   1. Sanity checks: git and python3 present, requirements importable.
#   2. Secret scan. Refuses to proceed if anything looks like a live API key.
#   3. git init (if needed), .gitignore already in place, first commit.
#   4. Optionally creates a GitHub repo via `gh` and pushes.
#
# Usage:
#   ./bootstrap.sh                          # init + commit only, no push
#   ./bootstrap.sh --push my-opsgraph        # also create+push a public repo
#   ./bootstrap.sh --push my-opsgraph --private
#   ./bootstrap.sh --push my-opsgraph --org my-team
#
# Safe to re-run. Each step checks whether it already happened.

set -euo pipefail

REPO_NAME=""
VISIBILITY="public"
ORG=""
DO_PUSH=false
SKIP_SCAN=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --push) DO_PUSH=true; REPO_NAME="${2:-}"; shift 2 ;;
    --private) VISIBILITY="private"; shift ;;
    --public) VISIBILITY="public"; shift ;;
    --org) ORG="${2:-}"; shift 2 ;;
    --skip-secret-scan)
      SKIP_SCAN=true
      echo "!! --skip-secret-scan set. Only use this if you already scanned by hand." >&2
      shift ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
done

say()  { printf '\033[1;36m==>\033[0m %s\n' "$1"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$1" >&2; }
die()  { printf '\033[1;31mFATAL\033[0m %s\n' "$1" >&2; exit 1; }

cd "$(dirname "$0")"

# ---------------------------------------------------------------- 1. sanity

say "Checking prerequisites"
command -v git    >/dev/null || die "git not found"
command -v python3 >/dev/null || die "python3 not found"

if [[ -f requirements.txt ]]; then
  python3 -c "import yaml" 2>/dev/null || warn "pyyaml not installed. Run: pip install -r requirements.txt --break-system-packages"
fi

# ---------------------------------------------------------------- 2. secret scan

if [[ "$SKIP_SCAN" == false ]]; then
  say "Scanning for literal secrets"
  # Patterns for the providers this repo actually talks to, plus generic
  # high-entropy key shapes. Not exhaustive; a human should still look.
  PATTERNS='sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}'
  HITS="$(grep -rInE "$PATTERNS" \
      --exclude-dir=.git --exclude-dir=graph --exclude-dir=staging \
      --exclude-dir=node_modules . 2>/dev/null || true)"
  if [[ -n "$HITS" ]]; then
    echo "$HITS" >&2
    die "possible literal secret(s) found above. Remove them (use \${ENV_VAR} references, see .factory/settings.json) or pass --skip-secret-scan if these are false positives you've verified."
  fi
  say "  clean"
fi

# ---------------------------------------------------------------- 3. git init + commit

if [[ ! -d .git ]]; then
  say "git init"
  git init -b main
else
  say "git repo already initialized"
fi

git config user.email >/dev/null 2>&1 || git config user.name >/dev/null 2>&1 || {
  die "no git identity set. Run:
  git config --global user.name \"Your Name\"
  git config --global user.email \"you@example.com\"
then re-run this script."
}

if [[ ! -f .gitignore ]]; then
  warn ".gitignore missing. This will happily commit graph/, staging/, and briefs/. Stopping."
  exit 1
fi

git add -A

if git diff --cached --quiet; then
  say "nothing to commit"
else
  say "committing"
  git commit -m "opsgraph: initial scaffold

Markdown-as-source-of-truth knowledge graph framework. Factory Missions +
Kimi K3 extraction tier + Claude validation/synthesis tier. See README.md
and docs/SPEC.md.

Status: draft v0.1, phase 1 (projection) not yet run against a real corpus."
fi

# ---------------------------------------------------------------- 4. push

if [[ "$DO_PUSH" == false ]]; then
  say "Done. No --push flag given, so nothing was sent to GitHub."
  say "Re-run with --push <repo-name> when ready."
  exit 0
fi

[[ -n "$REPO_NAME" ]] || die "--push requires a repo name: ./bootstrap.sh --push my-opsgraph"

if ! command -v gh >/dev/null; then
  die "gh (GitHub CLI) not found. Install it, run 'gh auth login', then re-run with --push. Or push manually:
  git remote add origin git@github.com:<you>/${REPO_NAME}.git
  git push -u origin main"
fi

gh auth status >/dev/null 2>&1 || die "gh is installed but not authenticated. Run: gh auth login"

TARGET="${ORG:+$ORG/}${REPO_NAME}"

if gh repo view "$TARGET" >/dev/null 2>&1; then
  say "GitHub repo $TARGET already exists, will push to it"
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "$(gh repo view "$TARGET" --json sshUrl -q .sshUrl)"
else
  say "Creating GitHub repo $TARGET ($VISIBILITY)"
  gh repo create "$TARGET" "--${VISIBILITY}" --source=. --remote=origin
fi

say "Pushing"
git push -u origin main

REPO_URL="$(gh repo view "$TARGET" --json url -q .url)"
say "Done: $REPO_URL"

cat <<EOF

Next:
  1. On GitHub, confirm the repo is ${VISIBILITY} the way you intended.
  2. If you're going to add real wiki/raw content, decide now whether that
     content belongs in THIS repo or a private one. README.md says: ship the
     framework, not the corpus.
  3. Set MOONSHOT_API_KEY locally, wire the customModels block from
     .factory/settings.json into ~/.factory/settings.json, and run the
     verification command in README.md before your first mission.
  4. Start at phase 1: hand-write ## Claims on ten pages, then
     python3 scripts/project_graph.py --strict
EOF
