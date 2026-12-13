"""Snapshot settimanale pubblico di tutti i dati del progetto, per replicare tutto altrove (Fabio, 13/12/2026).

    uv run python3 scripts/snapshot.py build  [--config pipeline/snapshot.json] [--week 2026-W50] [--dry-run]
    uv run python3 scripts/snapshot.py gc     [--config ...] [--keep 3]
    uv run python3 scripts/snapshot.py verify [--config ...] [--week 2026-W50]
    uv run python3 scripts/snapshot.py index  [--config ...] [--out SNAPSHOTS.md]

Copiato da mxmap-it/transparency-monitor tools/release/snapshot.py (commit 40ccaa2), #40. Differenze: percorso
(scripts/), testi di replica presi dalla configurazione (`replica_steps`, `scrub_note`, `pipeline_doc`).

Che cosa include: tutte le cartelle di dati elencate nella configurazione (`include`), prove comprese, più i file di
altri progetti che la pipeline legge (`external`). Escluso solo ciò che non è un dato (`exclude`: binari, lock, pid).

Come è fatto (pensato per riusarlo negli altri progetti: cambia solo la configurazione):
- **Pacchetti per cartella**: ogni sottocartella di primo livello di una cartella inclusa è un pacchetto `tar.zst`
  deterministico (nomi in ordine, mtime 0, utente 0): se una settimana non cambia, il pacchetto ha lo stesso sha256 e
  non si riscrive. I pacchetti stanno in `<store>/packs/<sha256>.tar.zst` e sono condivisi fra le settimane.
- **Cartelle a sola aggiunta** (`append_only`, es. l'archivio delle prove `blobs/sha256/`, dove un file non si
  riscrive mai): ogni settimana un pacchetto con i soli file nuovi; il manifest elenca tutti i pacchetti dall'inizio.
- **sqlite** copiati con l'API di backup (copia coerente anche mentre un lavoro scrive).
- **Pulizia** (unica eccezione alla pubblicazione integrale): l'IP di uscita della linea di casa. Gli IP si raccolgono
  in memoria dalle colonne `exit_ip` dei database e dall'uscita attuale del tunnel, non si scrivono mai su disco.
  Colonne `exit_ip` svuotate; un file di testo che contiene l'IP esce con «[IP omesso]»; un file binario o compresso
  che lo contiene resta fuori ed è elencato nel manifest. Chiavi private (`BEGIN … PRIVATE KEY`): file escluso.
- **Manifest** `<store>/<settimana>/manifest.json`: pacchetti con sha256 e dimensioni, file per pacchetto, esclusioni,
  pulizie, commit del codice; `REPLICA.md` con i comandi; `<store>/latest.json` punta all'ultima settimana.
"""
from __future__ import annotations

import argparse
import fnmatch
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "visibilita-pa.snapshot-manifest/0.1"  # stesso schema del riferimento: un solo formato per il meta-progetto
TEXT_SUFFIXES = {".csv", ".tsv", ".json", ".jsonl", ".log", ".txt", ".md", ".html", ".htm", ".xml", ".yaml", ".yml",
                 ".sql", ".ndjson"}
REDACTED = "[IP omesso]"
RX_PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")
CHUNK = 8 << 20
ZSTD = ["zstd", "-q", "-T4", "-6", "-c"]


# --- configurazione e IP da pulire ------------------------------------------------------------------------------

def load_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    for k in ("project", "store", "include"):
        if k not in cfg:
            raise SystemExit(f"configurazione senza {k!r}: {path}")
    cfg.setdefault("exclude", [])
    cfg.setdefault("append_only", [])
    cfg.setdefault("external", [])
    cfg.setdefault("public_url", "")
    cfg.setdefault("replica_steps", [])
    cfg.setdefault("scrub_note", "Unica pulizia: l'IP di uscita della linea di casa usata per le controprove.")
    cfg.setdefault("pipeline_doc", "pipeline/PIPELINE.md")
    return cfg


def excluded(rel: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(Path(rel).name, p) for p in patterns)


def is_sqlite(p: Path) -> bool:
    try:
        with p.open("rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def home_ips(roots: list[Path], exclude: list[str], probe: bool = True) -> set[str]:
    """IP di uscita della linea di casa: colonne `exit_ip` di ogni sqlite incluso, più l'uscita attuale del tunnel
    (se risponde). Solo in memoria."""
    ips: set[str] = set()
    for base in roots:
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            rel = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
            if not p.is_file() or excluded(rel, exclude) or p.suffix in (".sqlite-wal", ".sqlite-shm") or not is_sqlite(p):
                continue
            try:
                c = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=30)
                for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                    cols = [r[1] for r in c.execute(f'PRAGMA table_info("{t}")')]
                    if "exit_ip" in cols:
                        ips.update(v for (v,) in c.execute(f'SELECT DISTINCT exit_ip FROM "{t}"') if v)
                c.close()
            except sqlite3.Error:
                continue
    if probe:
        r = subprocess.run(["curl", "-s", "-m", "20", "--socks5-hostname", "127.0.0.1:1080", "https://ifconfig.me"],
                           capture_output=True, text=True)
        if r.returncode == 0 and re.fullmatch(r"[0-9a-fA-F.:]{7,45}", r.stdout.strip()):
            ips.add(r.stdout.strip())
    return {ip.strip() for ip in ips if re.fullmatch(r"[0-9a-fA-F.:]{7,45}", ip.strip())}


def ip_regex(ips: set[str]):
    if not ips:
        return None
    alt = b"|".join(re.escape(ip.encode()) for ip in sorted(ips, key=len, reverse=True))
    return re.compile(rb"(?<![0-9.])(?:" + alt + rb")(?![0-9])")


def contains(p: Path, rx, gz: bool = False) -> tuple[bool, bool]:
    """(contiene un IP di casa, contiene una chiave privata), letto a blocchi (anche dentro un .gz)."""
    hit_ip = hit_key = False
    tail = b""
    opener = gzip.open if gz else open
    try:
        with opener(p, "rb") as f:
            while True:
                b = f.read(CHUNK)
                if not b:
                    break
                buf = tail + b
                if rx is not None and not hit_ip and rx.search(buf):
                    hit_ip = True
                if not hit_key and RX_PRIVATE_KEY.search(buf):
                    hit_key = True
                if hit_ip and hit_key:
                    break
                tail = buf[-128:]
    except (OSError, EOFError, gzip.BadGzipFile):
        pass
    return hit_ip, hit_key


# --- copia pulita dei singoli file -------------------------------------------------------------------------------

def scrub_sqlite(src: Path, dst: Path, ips: set[str]) -> int:
    """Copia coerente (API di backup), colonne exit_ip svuotate e IP di casa tolti da ogni colonna di testo.
    Restituisce le celle cambiate."""
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=60)
    d = sqlite3.connect(dst)
    s.backup(d)
    s.close()
    changed = 0
    for (t,) in d.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        cols = [(r[1], (r[2] or "").upper()) for r in d.execute(f'PRAGMA table_info("{t}")')]
        for col, typ in cols:
            if col == "exit_ip":
                changed += d.execute(f'UPDATE "{t}" SET "{col}"=\'\' WHERE COALESCE("{col}", \'\')!=\'\'').rowcount
            elif typ in ("", "TEXT") or "CHAR" in typ or "CLOB" in typ:
                for ip in ips:
                    changed += d.execute(f'UPDATE "{t}" SET "{col}"=replace("{col}", ?, ?) '
                                         f'WHERE typeof("{col}")=\'text\' AND instr("{col}", ?)>0',
                                         (ip, REDACTED, ip)).rowcount
    d.commit()
    d.execute("PRAGMA journal_mode=DELETE")
    if changed:
        d.execute("VACUUM")  # nessuna traccia del valore vecchio nelle pagine libere
    d.close()
    return changed


def scrub_text(src: Path, dst: Path, rx) -> None:
    with src.open("rb") as f, dst.open("wb") as g:
        data = f.read()
        g.write(rx.sub(REDACTED.encode(), data))


# --- pacchetti ---------------------------------------------------------------------------------------------------

def tarinfo(name: str, size: int, mode: int) -> tarfile.TarInfo:
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = size, 0, 0, 0, "", ""
    ti.mode = 0o755 if mode & 0o111 else 0o644
    return ti


def write_pack(store: Path, entries: list[tuple[str, Path]], dry_run: bool) -> dict:
    """entries: (nome nell'archivio, file da leggere), già in ordine. Pacchetto deterministico, deduplicato per sha256."""
    raw = sum(p.stat().st_size for _, p in entries)
    if dry_run:
        return {"sha256": "", "bytes": 0, "raw_bytes": raw, "files": len(entries)}
    (store / "packs").mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=store / "packs", suffix=".part")
    h = hashlib.sha256()
    size = 0
    with os.fdopen(fd, "wb") as out:
        z = subprocess.Popen(ZSTD, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

        def pump():
            nonlocal size
            for b in iter(lambda: z.stdout.read(CHUNK), b""):
                h.update(b)
                out.write(b)
                size += len(b)

        import threading
        th = threading.Thread(target=pump)
        th.start()
        with tarfile.open(fileobj=z.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tf:
            for name, p in entries:
                st = p.stat()
                with p.open("rb") as f:
                    tf.addfile(tarinfo(name, st.st_size, st.st_mode), f)
        z.stdin.close()
        th.join()
        if z.wait():
            raise SystemExit("zstd fallito")
    sha = h.hexdigest()
    final = store / "packs" / f"{sha}.tar.zst"
    if final.exists():
        os.unlink(tmp)
    else:
        os.replace(tmp, final)
        os.chmod(final, 0o644)
    return {"sha256": sha, "bytes": size, "raw_bytes": raw, "files": len(entries)}


def units(cfg: dict) -> list[tuple[str, list[Path]]]:
    """(nome del pacchetto, file) per ogni sottocartella di primo livello delle cartelle incluse; i file sciolti di una
    cartella inclusa vanno in `<cartella>/_files`."""
    out = []
    for inc in cfg["include"]:
        base = ROOT / inc
        if base.is_file():
            out.append((inc, [base]))
            continue
        if not base.is_dir():
            continue
        loose = [p for p in sorted(base.iterdir()) if p.is_file()]
        if loose:
            out.append((f"{inc}/_files", loose))
        for sub in sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink()):
            out.append((str(sub.relative_to(ROOT)), sorted(q for q in sub.rglob("*") if q.is_file() and not q.is_symlink())))
    return out


def previous_manifest(store: Path, week: str) -> dict | None:
    weeks = sorted(p.name for p in store.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-W\d{2}", p.name) and p.name < week) \
        if store.is_dir() else []
    for w in reversed(weeks):
        m = store / w / "manifest.json"
        if m.exists():
            return json.loads(m.read_text(encoding="utf-8"))
    return None


def read_index(store: Path, rel: str) -> set[str]:
    """Elenco dei file già pubblicati di una cartella a sola aggiunta (un nome per riga, gzip)."""
    p = store / rel if rel else None
    if not p or not p.exists():
        return set()
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return {line.rstrip("\n") for line in f if line.strip()}


def write_index(store: Path, rel: str, names: list[str]) -> None:
    p = store / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(p, "wb", mtime=0) as f:
        f.write("".join(n + "\n" for n in names).encode("utf-8"))
    os.chmod(p, 0o644)


def iso_week(now: datetime | None = None) -> str:
    y, w, _ = (now or datetime.now(timezone.utc)).isocalendar()
    return f"{y}-W{w:02d}"


def git_commit() -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip()


def cmd_build(a, cfg: dict) -> int:
    store = Path(cfg["store"])
    week = a.week or iso_week()
    prev = previous_manifest(store, week) or {}
    prev_append = {u["unit"]: u for u in prev.get("units", []) if u.get("append_only")}
    roots = [ROOT / i for i in cfg["include"]]
    ips = home_ips(roots, cfg["exclude"], probe=not a.no_probe)
    rx = ip_regex(ips)
    print(f"{datetime.now(timezone.utc):%FT%TZ} snapshot {cfg['project']} {week}: {len(ips)} IP di casa da pulire", flush=True)
    work = Path(tempfile.mkdtemp(prefix="snapshot-", dir=store if store.is_dir() else None))
    manifest = {"schema": SCHEMA, "project": cfg["project"], "week": week,
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code_commit": git_commit(),
                "code_repo": cfg.get("code_repo", ""), "public_url": cfg["public_url"], "units": [], "excluded": [],
                "scrubbed": [], "home_ips_redacted": len(ips)}
    all_units = units(cfg) + [(f"external/{e['dest']}", [Path(e["src"])]) for e in cfg["external"]]
    try:
        for unit, files in all_units:
            ext = unit.startswith("external/")
            app = unit in cfg["append_only"]
            entries = []
            seen_before = read_index(store, prev_append.get(unit, {}).get("index", "")) if app else set()
            for p in files:
                rel = unit[len("external/"):] if ext else str(p.relative_to(ROOT))
                name = f"external/{rel}" if ext else rel
                if not ext and excluded(rel, cfg["exclude"]):
                    continue
                if p.name.endswith(("-wal", "-shm", "-journal")) or not p.exists():
                    continue
                if app and name in seen_before:
                    continue
                src = p
                if is_sqlite(p):
                    dst = work / hashlib.sha256(name.encode()).hexdigest()
                    n = scrub_sqlite(p, dst, ips)
                    if n:
                        manifest["scrubbed"].append({"path": name, "kind": "sqlite", "cells": n})
                    src = dst
                else:
                    gz = p.suffix == ".gz"
                    hit_ip, hit_key = contains(p, rx, gz=gz)
                    if hit_key:
                        manifest["excluded"].append({"path": name, "reason": "private_key"})
                        continue
                    if hit_ip:
                        if p.suffix.lower() in TEXT_SUFFIXES:
                            dst = work / hashlib.sha256(name.encode()).hexdigest()
                            scrub_text(p, dst, rx)
                            manifest["scrubbed"].append({"path": name, "kind": "text"})
                            src = dst
                        else:
                            manifest["excluded"].append({"path": name, "reason": "home_ip_in_binary"})
                            continue
                entries.append((name, src))
            if app:
                prev_unit = prev_append.get(unit, {})
                packs = list(prev_unit.get("packs", []))
                all_files = sorted(seen_before | {n for n, _ in entries})
                if entries:
                    packs.append(write_pack(store, entries, a.dry_run))
                index = f"{week}/index-{hashlib.sha256(unit.encode()).hexdigest()[:12]}.txt.gz"
                if not a.dry_run:
                    write_index(store, index, all_files)
                info = {"unit": unit, "append_only": True, "packs": packs, "index": index,
                        "files": len(all_files), "bytes": sum(x["bytes"] for x in packs)}
            else:
                if not entries:
                    continue
                pk = write_pack(store, entries, a.dry_run)
                info = {"unit": unit, "packs": [pk], "files": pk["files"], "bytes": pk["bytes"]}
            manifest["units"].append(info)
            for src in {s for _, s in entries if s.is_relative_to(work)}:
                src.unlink(missing_ok=True)
            print(f"  {unit}: {info['files']} file, {info['bytes'] / 1e6:.1f} MB", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    manifest["total_bytes"] = sum(sum(p["bytes"] for p in u["packs"]) for u in manifest["units"])
    if a.dry_run:
        print(json.dumps({k: v for k, v in manifest.items() if k != "units"}, ensure_ascii=False, indent=1))
        return 0
    wdir = store / week
    wdir.mkdir(parents=True, exist_ok=True)
    (wdir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (wdir / "REPLICA.md").write_text(replica_md(manifest, cfg), encoding="utf-8")
    shutil.copy2(ROOT / "pipeline" / "replica.sh", store / "replica.sh")
    (store / "latest.json").write_text(json.dumps({"week": week, "manifest": f"{week}/manifest.json"}), encoding="utf-8")
    for p in (wdir, wdir / "manifest.json", wdir / "REPLICA.md", store / "replica.sh", store / "latest.json"):
        os.chmod(p, 0o755 if p.is_dir() or p.suffix == ".sh" else 0o644)
    print(f"{datetime.now(timezone.utc):%FT%TZ} snapshot {week}: {manifest['total_bytes'] / 1e9:.2f} GB, "
          f"{len(manifest['units'])} pacchetti, {len(manifest['scrubbed'])} file puliti, "
          f"{len(manifest['excluded'])} esclusi", flush=True)
    return 0


def replica_md(m: dict, cfg: dict) -> str:
    url = cfg["public_url"].rstrip("/")
    return f"""# Replica di {m['project']}, settimana {m['week']}

Snapshot completo dei dati ({m['total_bytes'] / 1e9:.2f} GB compressi, {len(m['units'])} pacchetti), codice al commit
`{m['code_commit']}`.

```
curl -fsSLO {url}/replica.sh
bash replica.sh {url} {m['week']} ./{m['project']}
```

`replica.sh` scarica il manifest e i pacchetti, ne verifica lo sha256 ed estrae i file al loro posto. Poi:

```
git clone https://github.com/{m.get('code_repo') or cfg.get('code_repo', '')} codice && cd codice
git checkout {m['code_commit']}
{chr(10).join(cfg["replica_steps"])}
```

{cfg["scrub_note"]} ({len(m['scrubbed'])} file puliti, {len(m['excluded'])} esclusi; elenco nel manifest).
"""


def referenced(store: Path, keep_weeks: list[str]) -> set[str]:
    out = set()
    for w in keep_weeks:
        m = json.loads((store / w / "manifest.json").read_text(encoding="utf-8"))
        for u in m["units"]:
            out.update(p["sha256"] for p in u["packs"])
    return out


def cmd_gc(a, cfg: dict) -> int:
    store = Path(cfg["store"])
    weeks = sorted(p.name for p in store.iterdir() if (p / "manifest.json").exists())
    keep, drop = weeks[-a.keep:], weeks[:-a.keep]
    refs = referenced(store, keep)
    freed = 0
    for w in drop:
        shutil.rmtree(store / w)
    for p in (store / "packs").glob("*.tar.zst"):
        if p.name.split(".")[0] not in refs:
            freed += p.stat().st_size
            p.unlink()
    for p in (store / "packs").glob("*.part"):
        p.unlink()
    print(f"gc: tenute {keep}, tolte {drop}, liberati {freed / 1e9:.2f} GB")
    return 0


def cmd_verify(a, cfg: dict) -> int:
    store = Path(cfg["store"])
    week = a.week or json.loads((store / "latest.json").read_text())["week"]
    m = json.loads((store / week / "manifest.json").read_text(encoding="utf-8"))
    rx = ip_regex(home_ips([ROOT / i for i in cfg["include"]], cfg["exclude"], probe=not a.no_probe))
    bad = leaks = 0
    for u in m["units"]:
        for pk in u["packs"]:
            p = store / "packs" / f"{pk['sha256']}.tar.zst"
            h = hashlib.sha256()
            with p.open("rb") as f:
                for b in iter(lambda: f.read(CHUNK), b""):
                    h.update(b)
            if h.hexdigest() != pk["sha256"]:
                bad += 1
                print(f"sha256 diverso: {u['unit']} {p.name}")
            if rx is not None and pack_has_ip(p, rx):
                leaks += 1
                print(f"IP di casa nel pacchetto: {u['unit']} {p.name}")
    print(f"verify {week}: {bad} pacchetti diversi, {leaks} con l'IP di casa")
    return 1 if bad or leaks else 0


def pack_has_ip(p: Path, rx) -> bool:
    """Controllo finale: l'IP di casa nel tar decompresso (non nei membri compressi a loro volta, già esclusi in build)."""
    z = subprocess.Popen(["zstd", "-dc", str(p)], stdout=subprocess.PIPE)
    tail, hit = b"", False
    for b in iter(lambda: z.stdout.read(CHUNK), b""):
        if rx.search(tail + b):
            hit = True
            break
        tail = b[-128:]
    z.kill()
    z.wait()
    return hit


def cmd_index(a, cfg: dict) -> int:
    """SNAPSHOTS.md per GitHub: le settimane disponibili con link e comandi di replica (la più recente per prima)."""
    store = Path(cfg["store"])
    url = cfg["public_url"].rstrip("/")
    weeks = sorted((p.name for p in store.iterdir() if (p / "manifest.json").exists()), reverse=True) if store.is_dir() else []
    rows = []
    for w in weeks:
        m = json.loads((store / w / "manifest.json").read_text(encoding="utf-8"))
        rows.append(f"| {w} | {m['created'][:10]} | {m['total_bytes'] / 1e9:.2f} GB | {len(m['units'])} | "
                    f"`{m['code_commit'][:10]}` | [manifest]({url}/{w}/manifest.json) · [replica]({url}/{w}/REPLICA.md) |")
    latest = weeks[0] if weeks else "latest"
    keep_note = cfg.get("retention_note", "Si tengono le ultime settimane; i pacchetti che non cambiano sono condivisi, quindi una settimana nuova occupa solo\nquello che è cambiato.")
    text = f"""# Snapshot settimanali dei dati

Ogni domenica il progetto pubblica uno snapshot **completo** dei suoi dati, prove comprese: chiunque può scaricarlo e
rifare tutto sul proprio server (decisione di Fabio, 13/12/2026). {cfg["scrub_note"]} Lo snapshot si fa con
`scripts/snapshot.py`, la configurazione è `pipeline/snapshot.json`, la pipeline è descritta in
[{cfg["pipeline_doc"]}]({cfg["pipeline_doc"]}).

## Replica dell'ultima settimana

```
curl -fsSLO {url}/replica.sh
bash replica.sh {url} {latest} ./{cfg['project']}
```

Lo script scarica il manifest e i pacchetti, verifica lo sha256 di ognuno ed estrae i file al loro posto; si può
interrompere e riprendere. Servono curl, sha256sum, zstd, tar e python3.

## Settimane disponibili

| settimana | creato | dimensione | pacchetti | commit del codice | file |
|---|---|---:|---:|---|---|
{chr(10).join(rows) if rows else "| — | | | | | |"}

{keep_note}
"""
    Path(a.out).write_text(text, encoding="utf-8")
    print(f"{a.out}: {len(weeks)} settimane")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("build", "gc", "verify", "index"))
    ap.add_argument("--out", default=str(ROOT / "SNAPSHOTS.md"))
    ap.add_argument("--config", type=Path, default=ROOT / "pipeline" / "snapshot.json")
    ap.add_argument("--week", default="")
    ap.add_argument("--keep", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-probe", action="store_true", help="non chiede l'IP attuale al tunnel (test)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    return {"build": cmd_build, "gc": cmd_gc, "verify": cmd_verify, "index": cmd_index}[a.cmd](a, cfg)


if __name__ == "__main__":
    sys.exit(main())
