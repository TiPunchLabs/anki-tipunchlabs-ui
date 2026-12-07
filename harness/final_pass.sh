#!/usr/bin/env bash
# Final evidence pass on the frozen commit: every run sequential, each under its own timeout.
set -u
cd "$(dirname "$0")/.."
LOG=docs/missions/2026-12-07-s2-poc/evidence/final-pass.log
echo "$(date -u +%FT%TZ) start head=$(git rev-parse HEAD) dirty=$(git status --porcelain -- addon harness tests | wc -l)" >> "$LOG"
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 1500 uv run python -m "$@" > "docs/missions/2026-12-07-s2-poc/evidence/final-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; }
r s2-n1-light  harness.scenario2 final-s2-n1-light native light
r s2-n2-light  harness.scenario2 final-s2-n2-light native light
r s2-a-light   harness.scenario2 final-s2-a-light addon light
r s2-n-dark    harness.scenario2 final-s2-n-dark native dark
r s2-a-dark    harness.scenario2 final-s2-a-dark addon dark
r s3-n         harness.scenarios345 3 final-s3-n native
r s3-a         harness.scenarios345 3 final-s3-a addon
r s4-n         harness.scenarios345 4 final-s4-n native
r s4-a         harness.scenarios345 4 final-s4-a addon
r s5-n         harness.scenarios345 5 final-s5-n native
r s5-a         harness.scenarios345 5 final-s5-a addon
r s1-n         harness.scenario1 final-s1-n native
r s1-a         harness.scenario1 final-s1-a addon
r s6           harness.scenario6 final-s6
r s7           harness.scenario7 final-s7
r s8-s1-n      harness.scenario1 final-s8-s1-n native 26.11b1
r s8-s1-a      harness.scenario1 final-s8-s1-a addon 26.11b1
r s8-s2-n      harness.scenario2 final-s8-s2-n native light 26.11b1
r s8-s2-a      harness.scenario2 final-s8-s2-a addon light 26.11b1
echo "$(date -u +%FT%TZ) end" >> "$LOG"
