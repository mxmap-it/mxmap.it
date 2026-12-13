"""Run the mxmap.it pipeline, whole or per stage (#38).

    uv run python3 pipeline/run.py --list            # stages, network needs, status
    uv run python3 pipeline/run.py                   # offline default: rebuild every derived
                                                     #   artifact from the committed data (= CI smoke)
    uv run python3 pipeline/run.py --all             # full production order incl. network stages
    uv run python3 pipeline/run.py --only kpi report # selected stages, in declared order
    uv run python3 pipeline/run.py --from confidence # offline stages from one onward

Every run appends one line per stage to pipeline/runs.jsonl (git-ignored).
Stages are declared in pipeline/stages.json (contract: pipeline/PIPELINE.md).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGES = json.loads((ROOT / "pipeline" / "stages.json").read_text(encoding="utf-8"))["stages"]
LOG = ROOT / "pipeline" / "runs.jsonl"


def sha() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip()


def restore_generated() -> None:
    paths = sorted({w for s in STAGES for w in s.get("writes", []) if not any(c in w for c in "*? ")})
    tracked = [
        p
        for p in paths
        if subprocess.run(["git", "ls-files", "--error-unmatch", p], cwd=ROOT, capture_output=True).returncode == 0
    ]
    if tracked:
        subprocess.run(["git", "checkout", "--", *tracked], cwd=ROOT)
        print(f"restored {len(tracked)} generated paths: {' '.join(tracked)}")


def select(a: argparse.Namespace) -> list[dict]:
    ids = [s["id"] for s in STAGES]
    if a.only:
        bad = [x for x in a.only if x not in ids]
        if bad:
            sys.exit(f"unknown stage(s): {bad}. Use --list.")
        return [s for s in STAGES if s["id"] in a.only]
    if a.all:
        return [s for s in STAGES if not s.get("status") and not s.get("manual")]
    chosen = [s for s in STAGES if s.get("offline_default")]
    if a.from_:
        if a.from_ not in ids:
            sys.exit(f"unknown stage {a.from_!r}")
        start = ids.index(a.from_)
        chosen = [s for s in chosen if ids.index(s["id"]) >= start]
    return chosen


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--from", dest="from_")
    ap.add_argument("--full-pages", action="store_true", help="offline run: build all entity pages, not a 300 sample")
    ap.add_argument(
        "--restore-generated",
        action="store_true",
        help="after the run, git-restore every tracked file declared as a stage output "
        "(keeps your PR free of regenerated artifacts; the nightly owns them)",
    )
    a = ap.parse_args()

    if a.list:
        for s in STAGES:
            flags = ["NET" if s.get("network") else "off"]
            if s.get("offline_default"):
                flags.append("default")
            if s.get("status"):
                flags.append(s["status"])
            if s.get("manual"):
                flags.append("manual")
            print(f"{s['id']:<22} {s['group']:<8} {s['kind']:<9} {' '.join(flags)}")
        return 0

    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    offline = not (a.all or a.only)
    failed = []
    for s in select(a):
        cmd = list(s["cmd"])
        if offline and s.get("offline_args") and not a.full_pages:
            cmd += s["offline_args"]
        print(f"\n=== {s['id']}: {' '.join(cmd)}", flush=True)
        t0 = time.time()
        rc = subprocess.run(cmd, cwd=ROOT).returncode
        dur = round(time.time() - t0, 1)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"run": run_id, "stage": s["id"], "rc": rc, "seconds": dur, "commit": sha()}) + "\n")
        if rc != 0:
            if s.get("allow_fail"):
                print(f"--- {s['id']} exited {rc} (allowed: signal only)")
                continue
            failed.append(s["id"])
            print(f"!!! {s['id']} failed (exit {rc}); stopping.", file=sys.stderr)
            break
    if a.restore_generated:
        restore_generated()
    print(f"\nrun {run_id}: {'FAILED at ' + failed[0] if failed else 'ok'} — log in pipeline/runs.jsonl")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
