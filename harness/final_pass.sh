#!/usr/bin/env bash
# Final evidence pass on a clean tree at the PR head. All S3a-S3c checks again, the S3d French and
# install-from-package runs, and the S4a review extras (native, add-on, French); every launch sequential, bounded,
# nice -n 19, software GL, Xvfb :72. Owner snapshot before the first and after the last launch, NVRM Xid count before
# and after (recorded, the pilot ruled Xid 56 background noise), the package built twice from the commit (same
# sha256), fixture F rebuilt for today, normalized end-state comparisons and the comparators, then
# harness.final_summary states what is green.
# Exit status (S3d review F1): 0 only when every required step succeeded. Each failure is logged as "FAILED <step>"
# and the script still runs the remaining steps that keep the evidence and the machine clean (Xvfb stop, owner
# snapshot after), then exits 1. A dirty tree is refused with exit 2 before anything runs.
# Every status is saved in rc before it is logged: "$(ts) ... $?" would log the status of the $(ts) substitution.
# Usage: harness/final_pass.sh <prefix> <evidence-dir>
set -u
P="${1:?prefix}"; EV="${2:?evidence dir}"
cd "$(dirname "$0")/.."
export AMU_EVIDENCE="$EV"
mkdir -p "$EV/integrity" "$EV/package"
LOG="$EV/$P-pass.log"
SNAP=(anki-ps mcp-ps install-listing install-treehash addons21-sha256 anki2-listing cache-anki-listing)
FAILED=0
ts() { date -u +%FT%TZ; }
fail() { FAILED=1; echo "$(ts) FAILED $*" >> "$LOG"; }
DIRTY=$(git status --porcelain | wc -l)
echo "$(ts) start head=$(git rev-parse HEAD) addon-tree=$(git rev-parse HEAD:addon) dirty=$DIRTY" >> "$LOG"
if [ "$DIRTY" != 0 ]; then echo "$(ts) refused: the tree is not clean" >> "$LOG"; exit 2; fi
if bash harness/owner_snapshot.sh "$EV/integrity" "before-$P" >> "$LOG" 2>&1; then
  echo "$(ts) owner snapshot before" >> "$LOG"
else fail "owner snapshot before"; fi
echo "$(ts) xid-before=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
uv run python scripts/build_ankiaddon.py --out "$EV/package" >> "$LOG" 2>&1 || fail "package build"
uv run python scripts/build_ankiaddon.py --out "$EV/package/rebuild" >> "$LOG" 2>&1 || fail "package rebuild"
PKG=$(ls "$EV"/package/*.ankiaddon 2>/dev/null | head -1)
if [ -n "$PKG" ] && cmp -s "$PKG" "$EV/package/rebuild/$(basename "$PKG")"; then R=identical; else R=DIFFERENT; fail "rebuild differs or missing"; fi
SHA=none; [ -n "$PKG" ] && SHA=$(sha256sum "$PKG" | cut -d' ' -f1)
echo "$(ts) package $(basename "${PKG:-none}") sha256=$SHA rebuild=$R" >> "$LOG"
FX="scratch/fixtures/F"
if [ -e "$FX" ]; then FX_OLD="scratch/fixtures/F-before-$P"; mv "$FX" "$FX_OLD"; echo "kept previous fixture as $FX_OLD" >> "$LOG"; fi
uv run python -m harness.fixture "$FX" >> "$LOG" 2>&1 || fail "fixture build"
uv run python -m harness.snapshot take "$FX" "$FX/snapshot-fixture.json" >> "$LOG" 2>&1 || fail "fixture snapshot"
r() { local name="$1"; shift; local t0 st; t0=$(date +%s)
  if timeout 2400 nice -n 19 uv run python -m "$@" > "$EV/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(ts) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"
  [ "$st" = OK ] || fail "run $name"; }
r s3a-n harness.s3a_check "$P-a-n" native
r s3a-a harness.s3a_check "$P-a-a" addon
r s3b-n harness.s3b_check "$P-b-n" native
r s3b-a harness.s3b_check "$P-b-a" addon
r s3c-n harness.s3c_check "$P-c-n" native
r s3c-a harness.s3c_check "$P-c-a" addon
r s3c-c harness.s3c_check "$P-c-c" conflict
r s3d-fr harness.s3d_check "$P-d-fr" fr
r s3d-pkg harness.s3d_check "$P-d-pkg" install "$PKG"
r s4a-n harness.s4a_check "$P-4a-n" native
r s4a-a harness.s4a_check "$P-4a-a" addon
r s4a-fr harness.s4a_check "$P-4a-fr" fr
r s4b-n harness.s4b_check "$P-4b-n" native
r s4b-a harness.s4b_check "$P-4b-a" addon
r s4b-fr harness.s4b_check "$P-4b-fr" fr
r s4b-c harness.s4b_check "$P-4b-c" conflict
r s4c-a harness.s4c_check "$P-4c-a" addon
r s4c-fr harness.s4c_check "$P-4c-fr" fr
if uv run python -c "from harness.launch import stop_xvfb; stop_xvfb()" >> "$LOG" 2>&1; then
  echo "$(ts) xvfb stopped by recorded PID" >> "$LOG"
else fail "xvfb stop"; fi
echo "$(ts) xid-after=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
bash harness/owner_snapshot.sh "$EV/integrity" "after-$P" >> "$LOG" 2>&1 || fail "owner snapshot after"
for f in "${SNAP[@]}"; do
  if diff -q "$EV/integrity/before-$P-$f.txt" "$EV/integrity/after-$P-$f.txt" > /dev/null 2>&1; then echo "$f identical"; else echo "$f DIFFERS"; fi
done > "$EV/integrity/owner-snapshot-diff-$P.txt"
SAME=$(grep -c identical "$EV/integrity/owner-snapshot-diff-$P.txt")
echo "$(ts) owner snapshot after: $SAME/${#SNAP[@]} identical" >> "$LOG"
[ "$SAME" = "${#SNAP[@]}" ] || fail "owner snapshot differs"
# The S3b comparator exits 1 while Image Occlusion pages differ (R2, named reservation); final_summary judges the
# S3b pair itself (IO pages named, any other difference fails), so its exit status is recorded, not required.
uv run python -m harness.s3b_compare "$EV/runs/$P-b-n/s3b-report.json" "$EV/runs/$P-b-a/s3b-report.json" \
  "$EV/$P-s3b-compare.json" >> "$LOG" 2>&1; rc=$?
echo "$(ts) s3b comparator exit=$rc (judged by final_summary)" >> "$LOG"
uv run python -m harness.s3c_compare "$EV/runs/$P-c-n/s3c-report.json" "$EV/runs/$P-c-a/s3c-report.json" \
  "$EV/runs/$P-c-c/s3c-report.json" "$EV/$P-s3c-compare.json" >> "$LOG" 2>&1; rc=$?
echo "$(ts) s3c comparator exit=$rc" >> "$LOG"; [ "$rc" = 0 ] || fail "s3c comparator"
uv run python -m harness.final_summary "$EV" "$P" "$PKG" "$EV/$P-summary.json" >> "$LOG" 2>&1; rc=$?
echo "$(ts) summary exit=$rc" >> "$LOG"; [ "$rc" = 0 ] || fail "summary"
echo "$(ts) end failed=$FAILED exit=$FAILED" >> "$LOG"
exit "$FAILED"
