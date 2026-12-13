#!/usr/bin/env bash
# Replica di uno snapshot settimanale (tools/release/snapshot.py): scarica manifest e pacchetti, verifica lo sha256,
# estrae i file al loro posto. Uso: bash replica.sh <url dello store> <settimana|latest> <cartella di destinazione>
# Servono curl, sha256sum, zstd, tar, python3. Ripartibile: i pacchetti già scaricati e verificati non si riscaricano.
set -euo pipefail
URL="${1:?url dello store, es. https://<host>/snapshots/mxmap}"
WEEK="${2:-latest}"
DEST="${3:-./replica}"
mkdir -p "$DEST/.packs"
if [ "$WEEK" = latest ]; then
  WEEK=$(curl -fsSL "$URL/latest.json" | python3 -c 'import sys,json; print(json.load(sys.stdin)["week"])')
fi
curl -fsSL "$URL/$WEEK/manifest.json" -o "$DEST/manifest-$WEEK.json"
python3 - "$DEST/manifest-$WEEK.json" > "$DEST/.packs/list" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
seen = set()
for u in m["units"]:
    for p in u["packs"]:
        if p["sha256"] not in seen:
            seen.add(p["sha256"]); print(p["sha256"], p["bytes"], u["unit"])
PY
n=$(wc -l < "$DEST/.packs/list"); i=0
while read -r sha bytes unit; do
  i=$((i+1)); f="$DEST/.packs/$sha.tar.zst"
  if [ ! -f "$f.ok" ]; then
    echo "[$i/$n] $unit ($((bytes/1000000)) MB)"
    curl -fsSL --retry 5 -C - "$URL/packs/$sha.tar.zst" -o "$f"
    echo "$sha  $f" | sha256sum -c --quiet - && touch "$f.ok"
  fi
  zstd -dc "$f" | tar -x -C "$DEST"
done < "$DEST/.packs/list"
echo "replica $WEEK in $DEST: $n pacchetti verificati ed estratti"
