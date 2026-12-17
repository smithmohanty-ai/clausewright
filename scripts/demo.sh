#!/bin/sh
# Phase 1 demo for screen recording. Runs offline on the committed synthetic corpus.
# Press Enter to move to each step.
set -e
cd "$(git rev-parse --show-toplevel)"
rm -rf .clausewright

step() {
  printf '\n\033[1;36m$ %s\033[0m' "$*"
  read -r _
  "$@" || true
}

note() {
  printf '\n\033[1;36m# %s\033[0m' "$*"
  read -r _
}

note "An amendment at the back changes the payment term in clause 4.2"
sed -n '/^4. PAYMENT/,/^$/p;/^AMENDMENT NO. 1/,/^$/p' corpus/doc-06.txt

step uv run clausewright run
step uv run clausewright show doc-06
step uv run clausewright show doc-09
step uv run clausewright compare
