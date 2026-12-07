#!/usr/bin/env bash
# Final evidence pass on the frozen commit: every run sequential, each under its own timeout.
set -u
P="${1:-final}"
cd "$(dirname "$0")/.."
LOG=docs/missions/2026-12-07-s2-poc/evidence/$P-pass.log
echo "$(date -u +%FT%TZ) start head=$(git rev-parse HEAD) dirty=$(git status --porcelain -- addon harness tests | wc -l)" >> "$LOG"
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 1500 uv run python -m "$@" > "docs/missions/2026-12-07-s2-poc/evidence/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; }
r s2-n1-light  harness.scenario2 $P-s2-n1-light native light
r s2-n2-light  harness.scenario2 $P-s2-n2-light native light
r s2-a-light   harness.scenario2 $P-s2-a-light addon light
r s2-n-dark    harness.scenario2 $P-s2-n-dark native dark
r s2-a-dark    harness.scenario2 $P-s2-a-dark addon dark
r s3-n         harness.scenarios345 3 $P-s3-n native
r s3-a         harness.scenarios345 3 $P-s3-a addon
r s4-n         harness.scenarios345 4 $P-s4-n native
r s4-a         harness.scenarios345 4 $P-s4-a addon
r s5-n         harness.scenarios345 5 $P-s5-n native
r s5-a         harness.scenarios345 5 $P-s5-a addon
r s1-n         harness.scenario1 $P-s1-n native
r s1-a         harness.scenario1 $P-s1-a addon
r s6           harness.scenario6 $P-s6
r s7           harness.scenario7 $P-s7
r s8-s1-n      harness.scenario1 $P-s8-s1-n native 26.11b1
r s8-s1-a      harness.scenario1 $P-s8-s1-a addon 26.11b1
r s8-s2-n      harness.scenario2 $P-s8-s2-n native light 26.11b1
r s8-s2-a      harness.scenario2 $P-s8-s2-a addon light 26.11b1
r h6           harness.h6_check $P-h6
r mx-n-light   harness.matrix $P-mx-n-light native light
r mx-a-light   harness.matrix $P-mx-a-light addon light
r mx-n-dark    harness.matrix $P-mx-n-dark native dark
r mx-a-dark    harness.matrix $P-mx-a-dark addon dark
r probe        harness.probe_check $P-probe
# Normal add-on runs must never report a missing probe anchor (only the forced probe check does).
pf=$(grep -l "probe failed" docs/missions/2026-12-07-s2-poc/evidence/runs/$P-*/anki.log 2>/dev/null | grep -v "/$P-probe/" | wc -l)
echo "$(date -u +%FT%TZ) probe-failed-in-normal-runs=$pf" >> "$LOG"
echo "$(date -u +%FT%TZ) end" >> "$LOG"
