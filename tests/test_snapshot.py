"""#40 — copiati da transparency-monitor. Snapshot settimanale pubblico (scripts/snapshot.py, Fabio 13/12/2026): pulizia del solo IP di casa,
pacchetti deterministici e deduplicati, cartelle a sola aggiunta incrementali, verifica."""

import gzip
import importlib.util
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "snapshot", ROOT / "scripts" / "snapshot.py"
)
snap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snap)

HOME = "203.0.113.77"  # TEST-NET-3, mai un IP vero


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    (root / "lavoro" / "res").mkdir(parents=True)
    (root / "archivio" / "blobs").mkdir(parents=True)
    c = sqlite3.connect(root / "lavoro" / "res" / "cc.sqlite")
    c.execute("CREATE TABLE results(url TEXT, exit_ip TEXT, note TEXT)")
    c.execute(
        "INSERT INTO results VALUES ('https://a.it', ?, ?)", (HOME, f"uscita {HOME} ok")
    )
    c.commit()
    c.close()
    (root / "lavoro" / "res" / "log.txt").write_text(
        f"connesso da {HOME}\naltro 2203.0.113.770\n", encoding="utf-8"
    )
    (root / "lavoro" / "res" / "shot.webp").write_bytes(b"RIFF" + HOME.encode())
    (root / "lavoro" / "res" / "data.csv").write_text(
        "rup,ente\nMario Rossi,Comune\n", encoding="utf-8"
    )
    (root / "lavoro" / "res" / "app.lock").write_text("")
    (root / "archivio" / "blobs" / "a1").write_bytes(b"blob uno")
    monkeypatch.setattr(snap, "ROOT", root)
    cfg = {
        "project": "t",
        "store": str(tmp_path / "store"),
        "public_url": "https://example.org/s",
        "include": ["lavoro", "archivio"],
        "append_only": ["archivio/blobs"],
        "exclude": ["*.lock"],
        "external": [],
    }
    cfgp = tmp_path / "cfg.json"
    cfgp.write_text(json.dumps(cfg))
    (root / "pipeline").mkdir()
    (root / "pipeline" / "replica.sh").write_text("#!/bin/sh\n")
    return root, cfgp, Path(cfg["store"])


def _extract(store, week, dest):
    m = json.loads((store / week / "manifest.json").read_text())
    for u in m["units"]:
        for p in u["packs"]:
            z = subprocess.run(
                ["zstd", "-dc", str(store / "packs" / f"{p['sha256']}.tar.zst")],
                capture_output=True,
                check=True,
            )
            subprocess.run(["tar", "-x", "-C", str(dest)], input=z.stdout, check=True)
    return m


def test_build_scrubs_only_home_ip_and_keeps_public_data(proj, tmp_path):
    root, cfgp, store = proj
    assert (
        snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
        == 0
    )
    out = tmp_path / "out"
    out.mkdir()
    m = _extract(store, "2026-W50", out)
    row = (
        sqlite3.connect(out / "lavoro" / "res" / "cc.sqlite")
        .execute("SELECT exit_ip, note FROM results")
        .fetchone()
    )
    assert row == ("", f"uscita {snap.REDACTED} ok")
    log = (out / "lavoro" / "res" / "log.txt").read_text(encoding="utf-8")
    assert (
        HOME not in log.replace("2203.0.113.770", "") and "2203.0.113.770" in log
    )  # confini dell'IP rispettati
    assert not (
        out / "lavoro" / "res" / "shot.webp"
    ).exists()  # binario con l'IP: fuori, elencato
    assert {"path": "lavoro/res/shot.webp", "reason": "home_ip_in_binary"} in m[
        "excluded"
    ]
    assert "Mario Rossi" in (out / "lavoro" / "res" / "data.csv").read_text(
        encoding="utf-8"
    )  # RUP: dati pubblici
    assert not (out / "lavoro" / "res" / "app.lock").exists()
    assert m["home_ips_redacted"] == 1 and HOME not in json.dumps(m)
    assert (
        snap.main(["verify", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
        == 0
    )


def test_unchanged_units_are_deduplicated_and_append_only_is_incremental(proj):
    root, cfgp, store = proj
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W49", "--no-probe"])
    n1 = len(list((store / "packs").glob("*.tar.zst")))
    (root / "archivio" / "blobs" / "b2").write_bytes(b"blob due")
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
    assert (
        len(list((store / "packs").glob("*.tar.zst"))) == n1 + 1
    )  # solo il pacchetto dei blob nuovi
    m = json.loads((store / "2026-W50" / "manifest.json").read_text())
    blobs = next(u for u in m["units"] if u["unit"] == "archivio/blobs")
    assert len(blobs["packs"]) == 2 and blobs["files"] == 2
    with gzip.open(store / blobs["index"], "rt") as f:
        assert f.read().split() == ["archivio/blobs/a1", "archivio/blobs/b2"]
    assert json.loads((store / "latest.json").read_text())["week"] == "2026-W50"


def test_gc_keeps_referenced_packs(proj):
    root, cfgp, store = proj
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W49", "--no-probe"])
    (root / "lavoro" / "res" / "data.csv").write_text(
        "rup,ente\nAnna Bianchi,Comune\n", encoding="utf-8"
    )
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
    assert snap.main(["gc", "--config", str(cfgp), "--keep", "1"]) == 0
    assert not (store / "2026-W49").exists()
    assert (
        snap.main(["verify", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
        == 0
    )


def test_private_key_file_is_excluded(proj, tmp_path):
    root, cfgp, store = proj
    (root / "lavoro" / "res" / "k.txt").write_text(
        "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n"
    )
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
    m = json.loads((store / "2026-W50" / "manifest.json").read_text())
    assert {"path": "lavoro/res/k.txt", "reason": "private_key"} in m["excluded"]


def test_index_lists_weeks_with_replica_commands(proj, tmp_path):
    root, cfgp, store = proj
    snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
    out = tmp_path / "SNAPSHOTS.md"
    assert snap.main(["index", "--config", str(cfgp), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert (
        "bash replica.sh https://example.org/s 2026-W50" in text
        and "| 2026-W50 |" in text
    )


# --- specifici di mxmap (#40) ---


def test_root_files_are_units_and_replica_steps_come_from_config(proj, tmp_path):
    root, cfgp, store = proj
    (root / "kpi.json").write_text('{"isd": 53.5}', encoding="utf-8")
    cfg = json.loads(cfgp.read_text())
    cfg["include"].append("kpi.json")
    cfg["replica_steps"] = ["uv run python3 pipeline/run.py"]
    cfgp.write_text(json.dumps(cfg))
    assert (
        snap.main(["build", "--config", str(cfgp), "--week", "2026-W50", "--no-probe"])
        == 0
    )
    out = tmp_path / "out"
    out.mkdir()
    m = _extract(store, "2026-W50", out)
    assert any(u["unit"] == "kpi.json" for u in m["units"])
    assert json.loads((out / "kpi.json").read_text()) == {"isd": 53.5}
    assert (
        "uv run python3 pipeline/run.py"
        in (store / "2026-W50" / "REPLICA.md").read_text()
    )


def test_project_config_is_complete():
    cfg = snap.load_config(ROOT / "pipeline" / "snapshot.json")
    assert cfg["project"] == "mxmap" and cfg["store"].endswith("/snapshots/mxmap")
    for inc in cfg["include"]:
        assert (ROOT / inc).exists(), inc
    # i dati che la pipeline legge devono esserci tutti
    for must in ("data", "history", "contrib", "data.json", "kpi.json"):
        assert must in cfg["include"]
