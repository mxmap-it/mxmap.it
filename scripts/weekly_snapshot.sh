#!/bin/bash
# #40 — Snapshot settimanale pubblico di tutti i dati (decisione di Fabio, 13/12/2026): build, verifica (sha256 e IP
# di casa), pulizia delle settimane vecchie, link della settimana in SNAPSHOTS.md su GitHub (test prima del commit).
# Adattato da mxmap-it/transparency-monitor scripts/weekly_snapshot.sh.
# Cron (domenica 04:30, dopo visibilita-pa alle 03:30):
#   30 4 * * 0 /home/mxmap.it/mxmap/scripts/weekly_snapshot.sh >> /home/mxmap.it/mxmap/log/snapshot.log 2>&1
set -u
cd "$(dirname "$0")/.." || exit 1
export PATH="$HOME/.local/bin:$PATH"
mkdir -p log
exec 9>log/snapshot.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) snapshot già in corso"; exit 0; }
STORE=$(python3 -c 'import json;print(json.load(open("pipeline/snapshot.json"))["store"])')
mkdir -p "$STORE"
MIN_FREE_GB=${MIN_FREE_GB:-25}
free_gb=$(df -BG --output=avail "$STORE" | tail -1 | tr -dc 0-9)
if [ "$free_gb" -lt "$MIN_FREE_GB" ]; then
  echo "$(date -u +%FT%TZ) spazio libero ${free_gb} GB < ${MIN_FREE_GB} GB: snapshot non fatto"; exit 2
fi
# Dati allineati a GitHub (la nightly committa su main): lo snapshot fotografa l'ultima versione pubblicata.
git pull -q --ff-only || echo "$(date -u +%FT%TZ) git pull non riuscito: snapshot del clone così com'è"
nice -n 15 ionice -c3 uv run python3 scripts/snapshot.py build || exit 1
nice -n 15 ionice -c3 uv run python3 scripts/snapshot.py verify || exit 1
uv run python3 scripts/snapshot.py gc --keep "${KEEP_WEEKS:-1}"
uv run python3 scripts/snapshot.py index --out SNAPSHOTS.md || exit 1
if ! git diff --quiet -- SNAPSHOTS.md; then
  if uv run pytest -q -x -p no:cacheprovider > log/snapshot-pytest.log 2>&1; then
    git checkout -q -- data/dns_cache 2>/dev/null  # i test toccano la cache committata: non è parte dello snapshot
    week=$(python3 -c "import json;print(json.load(open('$STORE/latest.json'))['week'])")
    git add SNAPSHOTS.md && git commit -q -m "SNAPSHOTS: snapshot settimanale $week (#40)" \
      -m "Generato da scripts/weekly_snapshot.sh (decisione di Fabio, 13/12/2026)." \
      -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_0181D48aKrMyKMS8CwrLNK4T"
    git push -q || echo "$(date -u +%FT%TZ) push non riuscito: SNAPSHOTS.md committato in locale, da pushare"
  else
    echo "$(date -u +%FT%TZ) test falliti: SNAPSHOTS.md non pubblicato (log/snapshot-pytest.log)"; exit 1
  fi
fi
echo "$(date -u +%FT%TZ) snapshot settimanale fatto"
