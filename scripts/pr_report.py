"""Review report ("rendiconto") for a pull request (#38).

Produces a Markdown report for the owner's review of an external contribution:
what changed (by category, with method-sensitive files flagged), validation of
every evidence record, the predicted effect of new mail-domain evidence (live
MX lookup, optional), and the numeric KPI delta between the base branch and
the PR after the offline pipeline has run.

Used by .github/workflows/pr-report.yml on every PR, and locally by the
owner's agent:  uv run python3 scripts/pr_report.py --base origin/main --head HEAD
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from mail_sovereignty import contrib

ROOT = Path(__file__).resolve().parent.parent
KPI_FILES = ("kpi.json", "eu-security/kpi.json")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout


def entity_index() -> dict[str, dict]:
    p = ROOT / "data.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text(encoding="utf-8"))
    m = d.get("municipalities", d) if isinstance(d, dict) else d
    return dict(m) if isinstance(m, dict) else {e["bfs"]: e for e in m}


async def predict(domains: list[str]) -> dict[str, dict]:
    from mail_sovereignty.preprocess import scan_municipality

    sem = asyncio.Semaphore(5)

    async def one(d: str):
        try:
            r = await scan_municipality(
                {"bfs": d, "name": d, "country": "", "website": f"https://{d}"}, sem
            )
            if r.get("domain") and r["domain"] != d:
                r = {"provider": "unknown", "mx": [], "reason": "no MX on domain"}
        except Exception as exc:  # noqa: BLE001 — a report must never crash on one domain
            r = {"provider": "?", "mx": [], "reason": f"lookup error: {exc}"}
        return d, r

    return dict(await asyncio.gather(*(one(d) for d in domains)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--dns", action="store_true", help="live MX lookup of new mail domains")
    ap.add_argument("--pytest-status", default="", help="e.g. 'passed' / 'failed'")
    ap.add_argument("--out", default="pr_report.md")
    a = ap.parse_args()

    merge_base = git("merge-base", a.base, a.head).strip() or a.base
    changed = [p for p in git("diff", "--name-only", merge_base, a.head).split() if p]
    stat = git("diff", "--shortstat", merge_base, a.head).strip()
    cats = contrib.categorize_paths(changed)
    commits = git("log", "--no-merges", "--format=- %h %s (%an)", f"{merge_base}..{a.head}").strip()

    L = ["# Contribution review report", ""]
    L += [f"Base `{merge_base[:10]}` → head `{git('rev-parse', '--short', a.head).strip()}` — {stat or 'no changes'}", ""]
    if a.pytest_status:
        L += [f"**Tests:** {a.pytest_status}", ""]

    # ---- attention points first (answer-first)
    flags = []
    if "method (classification / KPI logic)" in cats:
        flags.append("changes the **method** (classification or KPI logic): needs a methodology note, tests with hand-computed values, and your explicit approval")
    if "workflows / repo governance" in cats:
        flags.append("touches **workflows / governance** (.github/): check carefully for secrets use, new permissions, external actions")
    if "data" in cats:
        flags.append("edits **data files directly**: generated data should change only via the pipeline or evidence records")
    if not any(p.startswith(("AGENTS.md", "pipeline/", "contrib/README")) for p in changed) and (
        "method (classification / KPI logic)" in cats or "pipeline scripts" in cats
    ):
        flags.append("behaviour changed but **AGENTS.md / pipeline docs not updated** (stage contract rule 7)")
    L += ["## Attention points", ""]
    L += [f"- ⚠️ {f}" for f in flags] or ["- none: no method, workflow or direct data changes"]
    L += ["", "## Commits", "", commits or "_none_", "", "## Files by category", ""]
    for k, ps in sorted(cats.items()):
        L.append(f"- **{k}** ({len(ps)}): " + ", ".join(f"`{p}`" for p in ps[:15]) + (" …" if len(ps) > 15 else ""))

    # ---- evidence
    ev_files = [p for p in changed if p.startswith("contrib/evidence/") and p.endswith(".jsonl")]
    if ev_files:
        ents = entity_index()
        base_recs = set()
        for p in ev_files:
            txt = git("show", f"{merge_base}:{p}")
            rs, _ = contrib.parse_jsonl(txt, p)
            base_recs |= {json.dumps({k: v for k, v in r.items() if k != "_where"}, sort_keys=True) for r in rs}
        new, errs = [], []
        for p in ev_files:
            f = ROOT / p
            if not f.exists():
                continue
            rs, es = contrib.parse_jsonl(f.read_text(encoding="utf-8"), p)
            errs += es
            for r in rs:
                key = json.dumps({k: v for k, v in r.items() if k != "_where"}, sort_keys=True)
                if key not in base_recs:
                    r["_errors"] = contrib.validate_evidence(r, set(ents) or None if r["entity_id"].startswith("IT-") else None)
                    new.append(r)
        preds = {}
        if a.dns:
            doms = sorted({str(r.get("value", "")).lower() for r in new if r.get("claim") == "mail_domain" and not r["_errors"]})
            preds = asyncio.run(predict(doms)) if doms else {}
        L += ["", f"## Evidence records ({len(new)} new, {sum(1 for r in new if r['_errors'])} invalid)", ""]
        L += [f"- ❌ {e}" for e in errs]
        if new:
            L += ["| Entity | Claim | Value | Source | Kind | Now | Would become | Check |", "|---|---|---|---|---|---|---|---|"]
            for r in new:
                e = ents.get(r["entity_id"], {})
                now = f"{e.get('provider', '?')} ({e.get('classification_rule', '')})" if e else "—"
                will = "—"
                if r.get("claim") == "mail_domain":
                    if r.get("source_kind") not in contrib.AUTO_APPLY_KINDS:
                        will = "not applied (non-official source)"
                    elif r["entity_id"].startswith("IT-"):
                        pr = preds.get(str(r["value"]).lower())
                        will = f"{pr.get('provider')} · MX {', '.join(pr.get('mx') or []) or 'none'}" if pr else "applied at next nightly"
                    else:
                        will = "edit data/eu_security/research instead"
                else:
                    will = "owner decision (not auto-applied)"
                chk = "✅" if not r["_errors"] else "❌ " + "; ".join(r["_errors"])
                L.append(
                    f"| `{r['entity_id']}` {e.get('name', '')[:40]} | {r['claim']} | {r.get('value', '')} "
                    f"| [link]({r['source_url']}) {r['retrieved']} | {r['source_kind']} | {now} | {will} | {chk} |"
                )

    # ---- KPI delta
    L += ["", "## KPI delta (base committed → PR after offline pipeline)", ""]
    any_delta = False
    for kf in KPI_FILES:
        try:
            base = json.loads(git("show", f"{merge_base}:{kf}") or "null")
            head = json.loads((ROOT / kf).read_text(encoding="utf-8")) if (ROOT / kf).exists() else None
        except json.JSONDecodeError:
            continue
        if base is None or head is None:
            continue
        d = [x for x in contrib.numeric_delta(base, head) if "generated" not in x[0]]
        if d:
            any_delta = True
            L += [f"**{kf}** — {len(d)} values changed", "", "| Field | Base | PR |", "|---|---:|---:|"]
            L += [f"| `{p}` | {b} | {h} |" for p, b, h in d[:40]]
            if len(d) > 40:
                L.append(f"| … {len(d) - 40} more | | |")
            L.append("")
    if not any_delta:
        L.append("No KPI change.")

    L += [
        "",
        "## Owner checklist",
        "",
        "- [ ] Sources opened and official (spot-check at least 3 links)",
        "- [ ] Method changes: rationale + tests + docs updated, consistent with the frozen methodology",
        "- [ ] KPI deltas explained by the contribution",
        "- [ ] No personal data, no secrets, no new external actions in workflows",
        "- [ ] AGENTS.md / PIPELINE.md updated if agents must now work differently",
    ]
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {a.out}: {len(changed)} files, flags={len(flags)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
