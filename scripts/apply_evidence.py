"""Validate contributor evidence and turn it into preprocess overrides (#38).

Reads contrib/evidence/*.jsonl. Every record is validated (schema, official
source URL, date, no personal data, known entity). Only `mail_domain` claims
for Italian entities backed by an official source (official_site,
official_document, procurement_record) become overrides, written to
data/contrib_overrides.json and merged by preprocess after data/overrides.json.
`backend_provider` / `confirm` claims and LLM leads are recorded only: they go
to the owner's review, never change the data automatically.

Exit 1 on invalid records (the PR must be fixed), so CI catches bad evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mail_sovereignty import contrib

ROOT = Path(__file__).resolve().parent.parent
EVID = ROOT / "contrib" / "evidence"
OUT = ROOT / "data" / "contrib_overrides.json"


def known_ids() -> set[str] | None:
    ids: set[str] = set()
    p = ROOT / "data" / "municipalities_it.json"
    if p.exists():
        ids |= {e["id"] for e in json.loads(p.read_text(encoding="utf-8"))}
    r = ROOT / "data" / "eu_security" / "entities.json"
    if r.exists():
        d = json.loads(r.read_text(encoding="utf-8"))
        ents = d.get("entities", d) if isinstance(d, dict) else d
        ids |= {e["id"] for e in (ents.values() if isinstance(ents, dict) else ents)}
    return ids or None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="validate only, write nothing")
    args = ap.parse_args()
    ids = known_ids()
    recs, errs = [], []
    for f in sorted(EVID.glob("*.jsonl")):
        rs, es = contrib.parse_jsonl(f.read_text(encoding="utf-8"), f.name)
        errs += es
        for r in rs:
            errs += [f"{r['_where']}: {e}" for e in contrib.validate_evidence(r, ids)]
            recs.append(r)
    valid = [r for r in recs if not contrib.validate_evidence(r, ids)]
    overrides, conflicts = contrib.it_overrides(valid)
    for c in conflicts:
        print("CONFLICT", c)
    print(
        f"evidence: {len(recs)} records, {len(valid)} valid, "
        f"{len(overrides)} applied as overrides, {len(conflicts)} conflicts"
    )
    if errs:
        print("\n".join(f"INVALID {e}" for e in errs), file=sys.stderr)
        return 1
    if not args.check:
        OUT.write_text(
            json.dumps(overrides, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
