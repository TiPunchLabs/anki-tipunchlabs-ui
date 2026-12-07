#!/usr/bin/env bash
# Read-only snapshot of the owner's Anki install and data (names, sizes, mtimes, add-on hashes).
# Never reads collection, prefs or log contents. Usage: owner_snapshot.sh <out-dir> <label>
set -euo pipefail
out="$1"; label="$2"; mkdir -p "$out"
p="$out/$label"
date -u +%FT%TZ > "$p-time.txt"
ps -eo pid,lstart,cmd | grep -E '^ *[0-9]+ .{24} (anki|/usr/local/share/anki)' | grep -v grep > "$p-anki-ps.txt" || true
ps -eo pid,lstart,cmd | grep -E 'anki-mcp-server|AnkiConnect' | grep -v grep > "$p-mcp-ps.txt" || true
find /usr/local/share/anki -printf '%M %s %TY-%Tm-%Td_%TT %p\n' 2>/dev/null | sort -k4 > "$p-install-listing.txt"
find /usr/local/share/anki -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum > "$p-install-treehash.txt"
find "$HOME/.local/share/Anki2/addons21" -type f -print0 | sort -z | xargs -0 sha256sum > "$p-addons21-sha256.txt"
find "$HOME/.local/share/Anki2" -printf '%M %s %TY-%Tm-%Td_%TT %p\n' 2>/dev/null | sort -k4 > "$p-anki2-listing.txt"
find "$HOME/.cache/Anki" -printf '%M %s %TY-%Tm-%Td_%TT %p\n' 2>/dev/null | sort -k4 > "$p-cache-anki-listing.txt" || true
echo "snapshot $label written to $out"
