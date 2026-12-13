"""Keep the previous classification when tonight's "no MX" was a failed lookup (#41).

Owner's rule (2026-12-13): if an external resource cannot be fetched, use what you
had before. For DNS: an entity that was classified in the previous run, is now
``unknown`` on the **same domain**, and whose MX is not *definitively* absent
(NXDOMAIN / NoAnswer / NULL MX) keeps its previous entry, marked
``carried_forward``. After ``MAX_DAYS`` consecutive days without a definitive
answer the unknown is accepted (a domain that never answers is a real finding).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

MAX_DAYS = 7
SYSTEMIC_SHARE = 0.05  # > 5% of entities dropping in one night = resolver outage


def norm_domain(d: Any) -> str:
    return str(d or "").strip().lower().rstrip(".")


def is_candidate(prev: dict | None, cur: dict) -> bool:
    """Classified before, unknown now, same domain."""
    if not prev or prev.get("provider") in (None, "", "unknown"):
        return False
    if cur.get("provider") != "unknown":
        return False
    return bool(norm_domain(cur.get("domain"))) and norm_domain(
        cur.get("domain")
    ) == norm_domain(prev.get("domain"))


def decide(prev: dict, cur: dict, status: str, today: dt.date) -> tuple[dict, str]:
    """Return (entry to publish, action). ``status`` comes from ``dns.mx_status``."""
    if status == "none":
        return cur, "accepted_none"
    if status not in ("transient", "ok"):
        raise ValueError(f"unknown status {status!r}")
    prev_cf = prev.get("carried_forward") or {}
    try:
        since = dt.date.fromisoformat(prev_cf.get("since", ""))
    except ValueError:
        since = today
    if (today - since).days >= MAX_DAYS:
        return cur, "expired"
    kept = dict(prev)
    kept["carried_forward"] = {
        "since": since.isoformat(),
        "checked": today.isoformat(),
        "reason": "dns_transient"
        if status == "transient"
        else "dns_failed_during_scan",
    }
    return kept, "carried"


def assert_integrity(
    prev: dict[str, dict],
    before: dict[str, dict],
    after: dict[str, dict],
    actions: dict[str, str],
) -> None:
    """Carry-forward only ever restores a previous entry; nothing else changes."""
    errs = []
    if set(before) != set(after):
        errs.append("entity set changed")
    for k, e in after.items():
        act = actions.get(k)
        if act == "carried":
            base = {x: y for x, y in e.items() if x != "carried_forward"}
            ref = {x: y for x, y in prev[k].items() if x != "carried_forward"}
            if base != ref:
                errs.append(f"{k}: carried entry differs from previous run")
            if e.get("provider") in (None, "unknown"):
                errs.append(f"{k}: carried an unknown")
        elif e is not before[k] and e != before[k]:
            errs.append(f"{k}: changed without a carry action")
    if errs:
        raise AssertionError("carry_forward integrity: " + "; ".join(errs[:10]))
