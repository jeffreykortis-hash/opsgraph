#!/usr/bin/env bash
# secret_scan.sh — scan the repo for literal high-entropy secrets.
#
# Shared between bootstrap.sh and CI so the patterns never drift apart.
# Not exhaustive; a human should still look. Exits 1 with the offending
# lines on stderr if anything looks like a live key, 0 and "clean" otherwise.

set -euo pipefail
cd "$(dirname "$0")/.."

PATTERNS='sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}'

HITS="$(grep -rInE "$PATTERNS" \
    --exclude-dir=.git --exclude-dir=graph --exclude-dir=staging \
    --exclude-dir=node_modules . 2>/dev/null || true)"

if [[ -n "$HITS" ]]; then
  echo "$HITS" >&2
  echo "possible literal secret(s) found above." >&2
  exit 1
fi

echo "clean"
