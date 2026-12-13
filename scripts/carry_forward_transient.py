"""#41 — Keep yesterday's classification when tonight's "no MX" was a failed lookup.

Owner's rule (2026-12-13): if an external resource cannot be fetched, use what you
had before. Compares data.json with the previous run (the committed data.json,
`git show HEAD:data.json`, or --previous FILE), re-checks the MX of the entities that
fell from classified to unknown on the same domain (dns.mx_status), and restores the
previous entry when the absence is not definitive. Logic and invariants:
src/mail_sovereignty/carry_forward.py. Report: data/reports/carry_forward.json.

Resilient: any error here leaves data.json untouched (nightly step is non-blocking).
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

from mail_sovereignty import carry_forward as cf
from mail_sovereignty.dns import make_resolvers, mx_status

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
REPORT = ROOT / "data" / "reports" / "carry_forward.json"


def load_previous(path: str | None) -> dict:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    out = subprocess.run(
        ["git", "show", "HEAD:data.json"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return json.loads(out)


async def probe(domains: list[str]) -> dict[str, str]:
    resolvers = make_resolvers()
    sem = asyncio.Semaphore(10)

    async def one(d):
        async with sem:
            try:
                return d, await mx_status(d, resolvers)
            except Exception:  # noqa: BLE001
                return d, "transient"

    return dict(await asyncio.gather(*(one(d) for d in domains)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--previous", help="previous data.json (default: git HEAD)")
    ap.add_argument("--data", default=str(DATA), help="data.json to fix (default: repo root)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    today = dt.date.today()

    data_path = Path(a.data)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    cur = data["municipalities"]
    prev = load_previous(a.previous).get("municipalities", {})
    cands = [k for k, e in cur.items() if cf.is_candidate(prev.get(k), e)]
    doms = sorted({cf.norm_domain(cur[k]["domain"]) for k in cands})
    status = asyncio.run(probe(doms)) if doms else {}

    after, actions, rows = dict(cur), {}, []
    for k in cands:
        st = status.get(cf.norm_domain(cur[k]["domain"]), "transient")
        new, act = cf.decide(prev[k], cur[k], st, today)
        after[k], actions[k] = new, act
        rows.append(
            {
                "id": k,
                "name": cur[k].get("name", ""),
                "domain": cur[k].get("domain", ""),
                "previous_provider": prev[k].get("provider"),
                "mx_status": st,
                "action": act,
                "since": (new.get("carried_forward") or {}).get("since"),
            }
        )
    cf.assert_integrity(prev, cur, after, actions)

    by = collections.Counter(actions.values())
    systemic = len(cands) > cf.SYSTEMIC_SHARE * max(len(cur), 1)
    print(
        f"carry_forward: {len(cands)} classified→unknown on same domain; "
        f"carried {by['carried']}, accepted {by['accepted_none']}, expired {by['expired']}"
        + (" — SYSTEMIC DNS FAILURE suspected" if systemic else "")
    )
    if systemic:
        print("::warning::carry_forward: più del 5% degli enti caduti in una notte (guasto DNS?)")
    if a.dry_run:
        for r in rows[:30]:
            print(" ", r)
        return 0
    if by["carried"]:
        data["municipalities"] = after
        data["counts"] = dict(
            collections.Counter(e.get("provider", "unknown") for e in after.values()).most_common()
        )
        data_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        json.dumps(
            {"date": today.isoformat(), "candidates": len(cands), "by_action": dict(by),
             "systemic": systemic, "entities": rows},
            ensure_ascii=False, indent=1,
        ) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
