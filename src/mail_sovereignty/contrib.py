"""Agentic collaboration: evidence records, work queue, PR report helpers.

Pure logic (no network, no file layout assumptions beyond what callers pass),
so it is unit-tested and reused by:
  scripts/apply_evidence.py  evidence records -> data/contrib_overrides.json
  scripts/build_queue.py     data gaps -> contrib/queue/tasks.jsonl + QUEUE.md
  scripts/pr_report.py       review report ("rendiconto") for a pull request
  tests/test_pipeline_stages.py  stages.json <-> workflows consistency

See AGENTS.md and contrib/README.md for the human-readable contract.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter
from typing import Any, Iterable

# --------------------------------------------------------------------------
# Evidence records
# --------------------------------------------------------------------------

CLAIMS = {"mail_domain", "backend_provider", "confirm"}
SOURCE_KINDS = {
    "official_site",
    "official_document",
    "procurement_record",
    "third_party",
    "llm_lead",
}
# Only these kinds can change the data automatically (and only for mail_domain).
AUTO_APPLY_KINDS = {"official_site", "official_document", "procurement_record"}
REQUIRED = (
    "entity_id",
    "claim",
    "source_url",
    "source_kind",
    "retrieved",
    "contributor",
)
DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9-]+\.)+[a-z]{2,}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def validate_evidence(
    rec: dict[str, Any], known_ids: set[str] | None = None
) -> list[str]:
    """Return the list of problems of one evidence record (empty = valid)."""
    errs = [f"missing field {k!r}" for k in REQUIRED if not rec.get(k)]
    if errs:
        return errs
    claim = rec["claim"]
    if claim not in CLAIMS:
        errs.append(f"claim {claim!r} not in {sorted(CLAIMS)}")
    if rec["source_kind"] not in SOURCE_KINDS:
        errs.append(f"source_kind {rec['source_kind']!r} not in {sorted(SOURCE_KINDS)}")
    if not str(rec["source_url"]).startswith(("https://", "http://")):
        errs.append("source_url must be an http(s) URL you opened")
    d = str(rec["retrieved"])
    if not DATE_RE.match(d):
        errs.append("retrieved must be YYYY-MM-DD")
    else:
        try:
            if dt.date.fromisoformat(d) > dt.date.today() + dt.timedelta(days=1):
                errs.append("retrieved is in the future")
        except ValueError:
            errs.append("retrieved is not a valid date")
    value = str(rec.get("value") or "").strip().lower()
    if claim in ("mail_domain", "backend_provider") and not value:
        errs.append(f"claim {claim} needs a value")
    if claim == "mail_domain" and value and not DOMAIN_RE.match(value):
        errs.append(f"value {value!r} is not a bare domain (no @, no URL)")
    for field in ("value", "note"):
        if EMAIL_RE.search(str(rec.get(field) or "")):
            errs.append(
                f"{field} contains an e-mail address: give only the domain (no personal data)"
            )
    if known_ids is not None and rec["entity_id"] not in known_ids:
        errs.append(f"unknown entity_id {rec['entity_id']!r}")
    return errs


def parse_jsonl(text: str, source: str = "") -> tuple[list[dict], list[str]]:
    recs, errs = [], []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errs.append(f"{source}:{n}: invalid JSON ({exc.msg})")
            continue
        if not isinstance(obj, dict):
            errs.append(f"{source}:{n}: not a JSON object")
            continue
        obj["_where"] = f"{source}:{n}"
        recs.append(obj)
    return recs, errs


def it_overrides(records: Iterable[dict]) -> tuple[dict[str, dict], list[str]]:
    """Valid, auto-applicable mail_domain records -> preprocess overrides.

    Two records proposing different domains for the same entity cancel each
    other (reported, never applied): the owner decides.
    """
    proposals: dict[str, dict[str, dict]] = {}
    for r in records:
        if (
            r.get("claim") != "mail_domain"
            or r.get("source_kind") not in AUTO_APPLY_KINDS
        ):
            continue
        if not str(r.get("entity_id", "")).startswith("IT-"):
            continue
        dom = str(r["value"]).strip().lower().rstrip(".")
        proposals.setdefault(r["entity_id"], {}).setdefault(dom, r)
    out, conflicts = {}, []
    for eid, doms in sorted(proposals.items()):
        if len(doms) > 1:
            conflicts.append(f"{eid}: conflicting domains {sorted(doms)} — not applied")
            continue
        dom, r = next(iter(doms.items()))
        out[eid] = {
            "website": dom,
            "contrib_evidence": {
                "source_url": r["source_url"],
                "source_kind": r["source_kind"],
                "retrieved": r["retrieved"],
                "contributor": r["contributor"],
            },
        }
    return out, conflicts


# --------------------------------------------------------------------------
# Work queue
# --------------------------------------------------------------------------

TASK_TYPES = {
    "IT-DOMAIN": "Find the official mail domain of an Italian PA entity with no MX",
    "IT-BACKEND": "Find public evidence of the mailbox provider behind a security gateway",
    "IT-VERIFY": "Verify a low-confidence classification (0 < confidence < 0.60)",
    "EU-DOMAIN": "Document with an official source the mail domain of an EU security body",
}
CLAIM_TTL_DAYS = 21
EU_WEAK_KINDS = {"assumed_from_website", "llm_consensus", None}


def _conf(e: dict) -> float:
    try:
        return float(e.get("classification_confidence") or 0)
    except (TypeError, ValueError):
        return 0.0


def task_type_it(e: dict) -> str | None:
    rule = e.get("classification_rule")
    if rule == "gateway_no_primary":
        return "IT-BACKEND"
    if e.get("provider") == "unknown":
        return "IT-DOMAIN"
    if 0.0 < _conf(e) < 0.60:
        return "IT-VERIFY"
    return None


def parse_claim(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([a-z_]+)\s*:\s*(.+?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def claim_active(claim: dict[str, str], today: dt.date) -> bool:
    if claim.get("status", "claimed") not in ("claimed", "in_progress"):
        return False
    try:
        at = dt.date.fromisoformat(claim.get("claimed_at", ""))
    except ValueError:
        return False
    return (today - at).days <= CLAIM_TTL_DAYS


def build_tasks(
    it_entities: Iterable[dict],
    eu_entities: Iterable[dict],
    claims: dict[str, dict[str, str]],
    evidence_ids: set[str],
    today: dt.date,
) -> list[dict]:
    tasks = []
    for e in it_entities:
        if e.get("country") != "IT":
            continue
        t = task_type_it(e)
        if not t:
            continue
        tasks.append(
            {
                "id": f"{t}:{e['bfs']}",
                "type": t,
                "entity_id": e["bfs"],
                "name": e.get("name", ""),
                "country": "IT",
                "region": e.get("regione") or "",
                "domain": e.get("domain") or "",
                "provider": e.get("provider") or "",
                "hint": e.get("reason") or "",
            }
        )
    for e in eu_entities:
        kind = (e.get("domain_evidence") or {}).get("kind")
        if kind not in EU_WEAK_KINDS:
            continue
        tasks.append(
            {
                "id": f"EU-DOMAIN:{e['id']}",
                "type": "EU-DOMAIN",
                "entity_id": e["id"],
                "name": e.get("name_en") or e.get("name_native") or "",
                "country": e.get("country", ""),
                "region": "",
                "domain": e.get("primary_domain") or "",
                "provider": e.get("provider") or "",
                "hint": f"current evidence: {kind or 'none'}",
            }
        )
    for t in tasks:
        c = claims.get(t["id"])
        if t["entity_id"] in evidence_ids:
            t["status"] = "evidence_submitted"
        elif c and c.get("status") == "done":
            t["status"] = "done"
        elif c and claim_active(c, today):
            t["status"] = "claimed"
            t["claimed_by"] = c.get("claimed_by", "")
        else:
            t["status"] = "open"
    tasks.sort(key=lambda t: (t["type"], t["country"], t["region"], t["entity_id"]))
    return tasks


def render_queue_md(tasks: list[dict], generated: str, per_type: int = 40) -> str:
    by = Counter((t["type"], t["status"]) for t in tasks)
    lines = [
        "# Work queue",
        "",
        f"Generated {generated} by `scripts/build_queue.py` from the current data — do not edit by hand.",
        "Full list: `contrib/queue/tasks.jsonl`. How to claim and deliver: `contrib/README.md`.",
        "",
        "| Type | What | Open | Claimed | Evidence submitted | Done |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for tt, desc in TASK_TYPES.items():
        lines.append(
            f"| `{tt}` | {desc} | {by[(tt, 'open')]} | {by[(tt, 'claimed')]} "
            f"| {by[(tt, 'evidence_submitted')]} | {by[(tt, 'done')]} |"
        )
    for tt, desc in TASK_TYPES.items():
        open_ = [t for t in tasks if t["type"] == tt and t["status"] == "open"]
        lines += ["", f"## {tt} — {desc}", ""]
        if not open_:
            lines.append("_No open tasks._")
            continue
        lines += [
            "| Task id | Entity | Country/region | Domain | Hint |",
            "|---|---|---|---|---|",
        ]
        for t in open_[:per_type]:
            hint = t["hint"].replace("|", "/")[:90]
            name = t["name"].replace("|", "/")[:70]
            where = t["country"] + (f" / {t['region']}" if t["region"] else "")
            lines.append(f"| `{t['id']}` | {name} | {where} | {t['domain']} | {hint} |")
        if len(open_) > per_type:
            lines.append(f"| … | {len(open_) - per_type} more in tasks.jsonl | | | |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# PR report helpers
# --------------------------------------------------------------------------

METHOD_SENSITIVE = (
    "src/mail_sovereignty/classify.py",
    "src/mail_sovereignty/constants.py",
    "src/mail_sovereignty/historicize.py",
    "src/mail_sovereignty/stats.py",
    "src/mail_sovereignty/kpi.py",
    "src/mail_sovereignty/report.py",
    "src/mail_sovereignty/confidence.py",
    "src/mail_sovereignty/eu_security.py",
    "src/mail_sovereignty/postprocess.py",
    "src/mail_sovereignty/preprocess.py",
)


def categorize_paths(paths: Iterable[str]) -> dict[str, list[str]]:
    cats: dict[str, list[str]] = {}

    def put(k: str, p: str) -> None:
        cats.setdefault(k, []).append(p)

    for p in paths:
        if p in METHOD_SENSITIVE:
            put("method (classification / KPI logic)", p)
        elif p.startswith(".github/"):
            put("workflows / repo governance", p)
        elif p.startswith("contrib/evidence/"):
            put("evidence records", p)
        elif p.startswith("contrib/"):
            put("queue / claims", p)
        elif p.startswith("data/eu_security/research"):
            put("EU security directory", p)
        elif p.startswith(("data/", "history/")) or p.endswith(".json"):
            put("data", p)
        elif p.startswith("src/"):
            put("code (src)", p)
        elif p.startswith("scripts/") or p.startswith("pipeline/"):
            put("pipeline scripts", p)
        elif p.startswith("tests/"):
            put("tests", p)
        elif p.endswith((".md", ".html")):
            put("docs / pages", p)
        else:
            put("other", p)
    return cats


def numeric_delta(base: Any, head: Any, path: str = "") -> list[tuple[str, Any, Any]]:
    """Numeric leaves that differ between two JSON documents (added/removed included)."""
    out: list[tuple[str, Any, Any]] = []
    if isinstance(base, dict) or isinstance(head, dict):
        b = base if isinstance(base, dict) else {}
        h = head if isinstance(head, dict) else {}
        for k in sorted(set(b) | set(h), key=str):
            out += numeric_delta(b.get(k), h.get(k), f"{path}.{k}" if path else str(k))
        return out
    if isinstance(base, list) or isinstance(head, list):
        b = base if isinstance(base, list) else []
        h = head if isinstance(head, list) else []
        for i in range(max(len(b), len(h))):
            out += numeric_delta(
                b[i] if i < len(b) else None,
                h[i] if i < len(h) else None,
                f"{path}[{i}]",
            )
        return out
    num = (int, float)
    bn = isinstance(base, num) and not isinstance(base, bool)
    hn = isinstance(head, num) and not isinstance(head, bool)
    if (bn or hn) and base != head:
        out.append((path, base, head))
    return out


# --------------------------------------------------------------------------
# Pipeline stages <-> workflows consistency
# --------------------------------------------------------------------------

SCRIPT_RE = re.compile(r"scripts/([A-Za-z0-9_]+)\.py")
ENTRY_RE = re.compile(r"\buv run (preprocess|postprocess|validate)\b")


def workflow_commands(text: str) -> set[str]:
    """Script names and CLI entry points invoked by uncommented workflow lines."""
    found: set[str] = set()
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        found.update(SCRIPT_RE.findall(line))
        found.update(ENTRY_RE.findall(line))
    return found


def stage_commands(stages: list[dict]) -> set[str]:
    found: set[str] = set()
    for s in stages:
        cmd = " ".join(s.get("cmd", []))
        found.update(SCRIPT_RE.findall(cmd))
        found.update(ENTRY_RE.findall(cmd))
    return found


def missing_stages(stages: list[dict], workflow_texts: Iterable[str]) -> set[str]:
    wanted: set[str] = set()
    for t in workflow_texts:
        wanted |= workflow_commands(t)
    return wanted - stage_commands(stages)
