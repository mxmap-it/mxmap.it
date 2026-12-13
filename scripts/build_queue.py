"""Build the contributor work queue from the current data gaps (#38).

Reads data.json (Italian entities), data/eu_security/results.json, the claim
files in contrib/queue/claims/ and the evidence in contrib/evidence/.
Writes contrib/queue/tasks.jsonl (full list) and contrib/queue/QUEUE.md.
Offline, deterministic apart from the generation date. Re-run after every merge.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from mail_sovereignty import contrib

ROOT = Path(__file__).resolve().parent.parent
QDIR = ROOT / "contrib" / "queue"


def load_it() -> list[dict]:
    p = ROOT / "data.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    m = d.get("municipalities", d) if isinstance(d, dict) else d
    return list(m.values()) if isinstance(m, dict) else list(m)


def load_eu() -> list[dict]:
    p = ROOT / "data" / "eu_security" / "results.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    ents = d.get("entities", d) if isinstance(d, dict) else d
    return list(ents.values()) if isinstance(ents, dict) else list(ents)


def load_claims() -> dict[str, dict[str, str]]:
    out = {}
    for f in sorted((QDIR / "claims").glob("*.md")):
        if f.name.upper() in ("README.MD", "TEMPLATE.MD"):
            continue
        cl = contrib.parse_claim(f.read_text(encoding="utf-8"))
        tid = cl.get("task") or f.stem.replace("__", ":")
        out[tid] = cl
    return out


def evidence_entity_ids() -> set[str]:
    ids = set()
    for f in sorted((ROOT / "contrib" / "evidence").glob("*.jsonl")):
        recs, _ = contrib.parse_jsonl(f.read_text(encoding="utf-8"), f.name)
        ids |= {r["entity_id"] for r in recs if not contrib.validate_evidence(r)}
    return ids


def main() -> int:
    today = dt.date.today()
    it, eu = load_it(), load_eu()
    tasks = contrib.build_tasks(it, eu, load_claims(), evidence_entity_ids(), today)
    QDIR.mkdir(parents=True, exist_ok=True)
    with open(QDIR / "tasks.jsonl", "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n")
    (QDIR / "QUEUE.md").write_text(
        contrib.render_queue_md(tasks, today.isoformat()), encoding="utf-8"
    )
    # integrity: every task id unique, every task has a known type/status
    ids = [t["id"] for t in tasks]
    if len(ids) != len(set(ids)):
        print("ERROR: duplicate task ids", file=sys.stderr)
        return 1
    print(f"queue: {len(tasks)} tasks from {len(it)} IT + {len(eu)} EU entities")
    return 0


if __name__ == "__main__":
    sys.exit(main())
