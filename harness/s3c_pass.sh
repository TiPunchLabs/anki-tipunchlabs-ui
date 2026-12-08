#!/usr/bin/env bash
# S3c evidence pass on the committed head: owner snapshot before the first and after the last launch, NVRM Xid
# count around three sequential launches (native; add-on only if native completed; conflict stub only if the
# add-on run completed), a fixture rebuilt for today, the normalized end-state comparison and the S3c
# comparator (AC1-AC5). Usage: harness/s3c_pass.sh <prefix> <evidence-dir>
set -u
P="${1:?prefix}"; EV="${2:?evidence dir}"
cd "$(dirname "$0")/.."
export AMU_EVIDENCE="$EV"
mkdir -p "$EV/integrity"
LOG="$EV/$P-pass.log"
SNAP=(anki-ps mcp-ps install-listing install-treehash addons21-sha256 anki2-listing cache-anki-listing)
echo "$(date -u +%FT%TZ) start head=$(git rev-parse HEAD) dirty=$(git status --porcelain -- addon harness tests prototype | wc -l)" >> "$LOG"
if [ ! -f "$EV/integrity/before-anki-ps.txt" ]; then
  bash harness/owner_snapshot.sh "$EV/integrity" before >> "$LOG" 2>&1 && echo "$(date -u +%FT%TZ) owner snapshot before" >> "$LOG"
fi
echo "$(date -u +%FT%TZ) xid-before=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
# "studied today" and the 7-day window are relative to the build time: build F for this pass, in a new folder.
FX="scratch/fixtures/F"
if [ -e "$FX" ]; then FX_OLD="scratch/fixtures/F-before-$P"; mv "$FX" "$FX_OLD"; echo "kept previous fixture as $FX_OLD" >> "$LOG"; fi
uv run python -m harness.fixture "$FX" >> "$LOG" 2>&1
uv run python -m harness.snapshot take "$FX" "$FX/snapshot-fixture.json" >> "$LOG" 2>&1
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 2400 nice -n 19 uv run python -m "$@" > "$EV/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; [ "$st" = OK ]; }
if r native harness.s3c_check "$P-n" native; then
  r addon harness.s3c_check "$P-a" addon && r conflict harness.s3c_check "$P-c" conflict
else
  echo "$(date -u +%FT%TZ) addon and conflict skipped: native run did not complete" >> "$LOG"
fi
uv run python -c "from harness.launch import stop_xvfb; stop_xvfb()" >> "$LOG" 2>&1 && echo "$(date -u +%FT%TZ) xvfb stopped by recorded PID" >> "$LOG"
echo "$(date -u +%FT%TZ) xid-after=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
bash harness/owner_snapshot.sh "$EV/integrity" "after-$P" >> "$LOG" 2>&1
for f in "${SNAP[@]}"; do
  if diff -q "$EV/integrity/before-$f.txt" "$EV/integrity/after-$P-$f.txt" > /dev/null; then echo "$f identical"; else echo "$f DIFFERS"; fi
done > "$EV/integrity/owner-snapshot-diff-$P.txt" 2>&1
echo "$(date -u +%FT%TZ) owner snapshot after: $(grep -c identical "$EV/integrity/owner-snapshot-diff-$P.txt")/${#SNAP[@]} identical" >> "$LOG"
if [ -f "$EV/runs/$P-n/snapshot-end.json" ] && [ -f "$EV/runs/$P-a/snapshot-end.json" ]; then
uv run python - "$EV/runs/$P-n/snapshot-end.json" "$EV/runs/$P-a/snapshot-end.json" >> "$LOG" 2>&1 <<'PY'
import json, sys
from harness import snapshot
a, b = (json.load(open(p)) for p in sys.argv[1:3])
diff = snapshot.compare(a, b)
print(f"normalized-compare N vs A: {len(diff)} differences; logical N={a['logical_sha256'][:16]} A={b['logical_sha256'][:16]}")
for d in diff[:20]:
    print("  ", d)
PY
fi
if [ -f "$EV/runs/$P-c/s3c-report.json" ]; then
  uv run python -m harness.s3c_compare "$EV/runs/$P-n/s3c-report.json" "$EV/runs/$P-a/s3c-report.json" \
    "$EV/runs/$P-c/s3c-report.json" "$EV/$P-compare.json" >> "$LOG" 2>&1; rc=$?
  echo "$(date -u +%FT%TZ) compare exit=$rc" >> "$LOG"
fi
echo "$(date -u +%FT%TZ) end" >> "$LOG"
