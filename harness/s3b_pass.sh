#!/usr/bin/env bash
# S3b evidence pass on the committed head: owner snapshot before the first and after the last launch, NVRM Xid
# count around two sequential launches (native, then add-on only if native completed), the normalized end-state
# comparison and the S3b comparator (AC2, AC3, AC4, R8). Usage: harness/s3b_pass.sh <prefix> <evidence-dir>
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
[ -f scratch/fixtures/F/collection.anki2 ] || uv run python -m harness.fixture scratch/fixtures/F >> "$LOG" 2>&1
[ -f scratch/fixtures/F/snapshot-fixture.json ] || uv run python -m harness.snapshot take scratch/fixtures/F \
  scratch/fixtures/F/snapshot-fixture.json >> "$LOG" 2>&1
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 2400 nice -n 19 uv run python -m "$@" > "$EV/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; [ "$st" = OK ]; }
if r native harness.s3b_check "$P-n" native; then
  r addon harness.s3b_check "$P-a" addon
else
  echo "$(date -u +%FT%TZ) addon skipped: native run did not complete" >> "$LOG"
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
uv run python -m harness.s3b_compare "$EV/runs/$P-n/s3b-report.json" "$EV/runs/$P-a/s3b-report.json" \
  "$EV/$P-compare.json" >> "$LOG" 2>&1; rc=$?; echo "$(date -u +%FT%TZ) compare exit=$rc" >> "$LOG"
fi
echo "$(date -u +%FT%TZ) end" >> "$LOG"
