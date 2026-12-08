#!/usr/bin/env bash
# S3d final evidence pass on a clean tree at the release-candidate head. All S3a-S3c checks again, then the French
# run and the install-from-package run; every launch sequential, bounded, nice -n 19, software GL, Xvfb :72.
# Owner snapshot before the first and after the last launch, NVRM Xid count before and after (recorded, the pilot
# ruled Xid 56 background noise), the package built twice from the commit (same sha256), fixture F rebuilt for today,
# normalized end-state comparisons and the comparators, then harness.final_summary states what is green.
# Usage: harness/final_pass.sh <prefix> <evidence-dir>
set -u
P="${1:?prefix}"; EV="${2:?evidence dir}"
cd "$(dirname "$0")/.."
export AMU_EVIDENCE="$EV"
mkdir -p "$EV/integrity" "$EV/package"
LOG="$EV/$P-pass.log"
SNAP=(anki-ps mcp-ps install-listing install-treehash addons21-sha256 anki2-listing cache-anki-listing)
DIRTY=$(git status --porcelain | wc -l)
echo "$(date -u +%FT%TZ) start head=$(git rev-parse HEAD) addon-tree=$(git rev-parse HEAD:addon) dirty=$DIRTY" >> "$LOG"
if [ "$DIRTY" != 0 ]; then echo "$(date -u +%FT%TZ) refused: the tree is not clean" >> "$LOG"; exit 2; fi
bash harness/owner_snapshot.sh "$EV/integrity" "before-$P" >> "$LOG" 2>&1 && echo "$(date -u +%FT%TZ) owner snapshot before" >> "$LOG"
echo "$(date -u +%FT%TZ) xid-before=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
uv run python scripts/build_ankiaddon.py --out "$EV/package" >> "$LOG" 2>&1
uv run python scripts/build_ankiaddon.py --out "$EV/package/rebuild" >> "$LOG" 2>&1
PKG=$(ls "$EV"/package/*.ankiaddon | head -1)
if cmp -s "$PKG" "$EV/package/rebuild/$(basename "$PKG")"; then R=identical; else R=DIFFERENT; fi
echo "$(date -u +%FT%TZ) package $(basename "$PKG") sha256=$(sha256sum "$PKG" | cut -d' ' -f1) rebuild=$R" >> "$LOG"
FX="scratch/fixtures/F"
if [ -e "$FX" ]; then FX_OLD="scratch/fixtures/F-before-$P"; mv "$FX" "$FX_OLD"; echo "kept previous fixture as $FX_OLD" >> "$LOG"; fi
uv run python -m harness.fixture "$FX" >> "$LOG" 2>&1
uv run python -m harness.snapshot take "$FX" "$FX/snapshot-fixture.json" >> "$LOG" 2>&1
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 2400 nice -n 19 uv run python -m "$@" > "$EV/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; }
r s3a-n harness.s3a_check "$P-a-n" native
r s3a-a harness.s3a_check "$P-a-a" addon
r s3b-n harness.s3b_check "$P-b-n" native
r s3b-a harness.s3b_check "$P-b-a" addon
r s3c-n harness.s3c_check "$P-c-n" native
r s3c-a harness.s3c_check "$P-c-a" addon
r s3c-c harness.s3c_check "$P-c-c" conflict
r s3d-fr harness.s3d_check "$P-d-fr" fr
r s3d-pkg harness.s3d_check "$P-d-pkg" install "$PKG"
uv run python -c "from harness.launch import stop_xvfb; stop_xvfb()" >> "$LOG" 2>&1 && echo "$(date -u +%FT%TZ) xvfb stopped by recorded PID" >> "$LOG"
echo "$(date -u +%FT%TZ) xid-after=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
bash harness/owner_snapshot.sh "$EV/integrity" "after-$P" >> "$LOG" 2>&1
for f in "${SNAP[@]}"; do
  if diff -q "$EV/integrity/before-$P-$f.txt" "$EV/integrity/after-$P-$f.txt" > /dev/null; then echo "$f identical"; else echo "$f DIFFERS"; fi
done > "$EV/integrity/owner-snapshot-diff-$P.txt" 2>&1
echo "$(date -u +%FT%TZ) owner snapshot after: $(grep -c identical "$EV/integrity/owner-snapshot-diff-$P.txt")/${#SNAP[@]} identical" >> "$LOG"
uv run python -m harness.s3b_compare "$EV/runs/$P-b-n/s3b-report.json" "$EV/runs/$P-b-a/s3b-report.json" \
  "$EV/$P-s3b-compare.json" >> "$LOG" 2>&1; echo "$(date -u +%FT%TZ) s3b comparator exit=$? (1 expected while the Image Occlusion pages differ, R2)" >> "$LOG"
uv run python -m harness.s3c_compare "$EV/runs/$P-c-n/s3c-report.json" "$EV/runs/$P-c-a/s3c-report.json" \
  "$EV/runs/$P-c-c/s3c-report.json" "$EV/$P-s3c-compare.json" >> "$LOG" 2>&1; echo "$(date -u +%FT%TZ) s3c comparator exit=$?" >> "$LOG"
uv run python -m harness.final_summary "$EV" "$P" "$PKG" "$EV/$P-summary.json" >> "$LOG" 2>&1; rc=$?
echo "$(date -u +%FT%TZ) summary exit=$rc" >> "$LOG"
echo "$(date -u +%FT%TZ) end" >> "$LOG"
