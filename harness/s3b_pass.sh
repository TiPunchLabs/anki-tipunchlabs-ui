#!/usr/bin/env bash
# S3b evidence pass on the committed head: owner snapshot and NVRM Xid count around two sequential launches
# (native, add-on), then the normalized end-state comparison. Usage: harness/s3a_pass.sh <prefix> <evidence-dir>
set -u
P="${1:?prefix}"; EV="${2:?evidence dir}"
cd "$(dirname "$0")/.."
export AMU_EVIDENCE="$EV"
mkdir -p "$EV"
LOG="$EV/$P-pass.log"
echo "$(date -u +%FT%TZ) start head=$(git rev-parse HEAD) dirty=$(git status --porcelain -- addon harness tests prototype | wc -l)" >> "$LOG"
echo "$(date -u +%FT%TZ) xid-before=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
[ -f scratch/fixtures/F/collection.anki2 ] || uv run python -m harness.fixture scratch/fixtures/F >> "$LOG" 2>&1
[ -f scratch/fixtures/F/snapshot-fixture.json ] || uv run python -m harness.snapshot take scratch/fixtures/F \
  scratch/fixtures/F/snapshot-fixture.json >> "$LOG" 2>&1
r() { local name="$1"; shift; local t0=$(date +%s)
  if timeout 2400 nice -n 19 uv run python -m "$@" > "$EV/$P-$name.out" 2>&1; then st=OK; else st="FAIL($?)"; fi
  echo "$(date -u +%FT%TZ) $name $st $(( $(date +%s) - t0 ))s" >> "$LOG"; }
r native harness.s3b_check "$P-n" native
r addon  harness.s3b_check "$P-a" addon
uv run python -c "from harness.launch import stop_xvfb; stop_xvfb()" >> "$LOG" 2>&1 && echo "$(date -u +%FT%TZ) xvfb stopped by recorded PID" >> "$LOG"
echo "$(date -u +%FT%TZ) xid-after=$(journalctl -k -b | grep -c 'NVRM: Xid')" >> "$LOG"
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
  "$EV/$P-compare.json" >> "$LOG" 2>&1; echo "$(date -u +%FT%TZ) compare exit=$?" >> "$LOG"
echo "$(date -u +%FT%TZ) end" >> "$LOG"
