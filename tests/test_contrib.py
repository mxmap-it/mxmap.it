import datetime as dt
import json

from mail_sovereignty import contrib as c

TODAY = dt.date(2026, 12, 13)


def rec(**kw):
    base = {
        "entity_id": "IT-C1-m_pi",
        "claim": "mail_domain",
        "value": "istruzione.it",
        "source_url": "https://www.mim.gov.it/contatti",
        "source_kind": "official_site",
        "retrieved": "2026-12-10",
        "contributor": "claude-opus-5-5 via @someone",
    }
    base.update(kw)
    return base


class TestValidateEvidence:
    def test_valid(self):
        assert c.validate_evidence(rec(), {"IT-C1-m_pi"}) == []

    def test_missing_fields(self):
        errs = c.validate_evidence({"claim": "mail_domain"})
        assert "missing field 'entity_id'" in errs
        assert len(errs) == 5

    def test_bad_claim_kind_url_date(self):
        errs = c.validate_evidence(
            rec(
                claim="guess",
                source_kind="blog",
                source_url="ftp://x",
                retrieved="10/12/2026",
            )
        )
        assert len(errs) == 4

    def test_future_date(self):
        assert c.validate_evidence(rec(retrieved="2999-01-01")) == [
            "retrieved is in the future"
        ]

    def test_domain_must_be_bare(self):
        assert c.validate_evidence(rec(value="https://istruzione.it/"))
        assert c.validate_evidence(rec(value="istruzione.it")) == []

    def test_no_email_addresses(self):
        errs = c.validate_evidence(rec(note="scrivere a mario.rossi@istruzione.it"))
        assert errs == [
            "note contains an e-mail address: give only the domain (no personal data)"
        ]

    def test_value_required_for_domain_and_backend(self):
        assert c.validate_evidence(rec(value=""))
        assert c.validate_evidence(rec(claim="backend_provider", value=""))
        assert c.validate_evidence(rec(claim="confirm", value="")) == []

    def test_unknown_entity(self):
        assert c.validate_evidence(rec(), {"IT-other"}) == [
            "unknown entity_id 'IT-C1-m_pi'"
        ]


def test_parse_jsonl_skips_comments_and_reports_bad_lines():
    text = '# comment\n{"a": 1}\n\nnot json\n[1]\n'
    recs, errs = c.parse_jsonl(text, "f.jsonl")
    assert recs == [{"a": 1, "_where": "f.jsonl:2"}]
    assert len(errs) == 2 and errs[0].startswith("f.jsonl:4")


class TestItOverrides:
    def test_applies_official_mail_domain_only(self):
        recs = [
            rec(),
            rec(entity_id="IT-B", source_kind="llm_lead", value="b.it"),
            rec(entity_id="IT-C", claim="backend_provider", value="microsoft"),
            rec(entity_id="eu-x", value="x.eu"),
        ]
        out, conflicts = c.it_overrides(recs)
        assert list(out) == ["IT-C1-m_pi"]
        assert out["IT-C1-m_pi"]["website"] == "istruzione.it"
        assert out["IT-C1-m_pi"]["contrib_evidence"]["source_kind"] == "official_site"
        assert conflicts == []

    def test_conflicting_domains_not_applied(self):
        out, conflicts = c.it_overrides([rec(), rec(value="mim.gov.it")])
        assert out == {}
        assert len(conflicts) == 1

    def test_same_domain_twice_is_fine(self):
        out, conflicts = c.it_overrides([rec(), rec(value="Istruzione.it.")])
        assert list(out) == ["IT-C1-m_pi"] and conflicts == []


IT = [
    {
        "bfs": "IT-1",
        "country": "IT",
        "provider": "unknown",
        "classification_rule": "no_mx",
    },
    {
        "bfs": "IT-2",
        "country": "IT",
        "provider": "unknown",
        "classification_rule": "gateway_no_primary",
    },
    {
        "bfs": "IT-3",
        "country": "IT",
        "provider": "aruba",
        "classification_confidence": "0.5",
    },
    {
        "bfs": "IT-4",
        "country": "IT",
        "provider": "aruba",
        "classification_confidence": "0.9",
    },
    {
        "bfs": "IT-5",
        "country": "IT",
        "provider": "aruba",
        "classification_confidence": "0.0",
    },
    {"bfs": "DE-1", "country": "DE", "provider": "unknown"},
]
EU = [
    {
        "id": "eu-a",
        "country": "FR",
        "domain_evidence": {"kind": "assumed_from_website"},
    },
    {"id": "eu-b", "country": "FR", "domain_evidence": {"kind": "contact_page"}},
    {"id": "eu-c", "country": "DE", "domain_evidence": None},
    {"id": "eu-d", "country": "DE", "domain_evidence": {"kind": "llm_consensus"}},
]


class TestBuildTasks:
    def test_types_and_counts(self):
        tasks = c.build_tasks(IT, EU, {}, set(), TODAY)
        ids = [t["id"] for t in tasks]
        assert ids == [
            "EU-DOMAIN:eu-c",
            "EU-DOMAIN:eu-d",
            "EU-DOMAIN:eu-a",
            "IT-BACKEND:IT-2",
            "IT-DOMAIN:IT-1",
            "IT-VERIFY:IT-3",
        ]
        assert {t["status"] for t in tasks} == {"open"}

    def test_status_from_claims_and_evidence(self):
        claims = {
            "IT-DOMAIN:IT-1": {"claimed_by": "x", "claimed_at": "2026-12-01"},
            "IT-VERIFY:IT-3": {
                "claimed_by": "y",
                "claimed_at": "2026-10-01",
            },  # expired
            "EU-DOMAIN:eu-a": {"status": "done"},
        }
        tasks = {t["id"]: t for t in c.build_tasks(IT, EU, claims, {"IT-2"}, TODAY)}
        assert tasks["IT-DOMAIN:IT-1"]["status"] == "claimed"
        assert tasks["IT-DOMAIN:IT-1"]["claimed_by"] == "x"
        assert tasks["IT-VERIFY:IT-3"]["status"] == "open"
        assert tasks["EU-DOMAIN:eu-a"]["status"] == "done"
        assert tasks["IT-BACKEND:IT-2"]["status"] == "evidence_submitted"

    def test_render_counts(self):
        tasks = c.build_tasks(IT, EU, {}, set(), TODAY)
        md = c.render_queue_md(tasks, "2026-12-13", per_type=1)
        assert "| `EU-DOMAIN` |" in md and "| 3 | 0 | 0 | 0 |" in md
        assert "2 more in tasks.jsonl" in md


def test_parse_claim_and_ttl():
    cl = c.parse_claim("claimed_by: agent-x\nclaimed_at: 2026-12-01\nstatus: claimed\n")
    assert cl == {
        "claimed_by": "agent-x",
        "claimed_at": "2026-12-01",
        "status": "claimed",
    }
    assert c.claim_active(cl, TODAY)
    assert not c.claim_active({**cl, "claimed_at": "2026-11-01"}, TODAY)
    assert not c.claim_active({**cl, "claimed_at": "bad"}, TODAY)
    assert not c.claim_active({**cl, "status": "abandoned"}, TODAY)


def test_categorize_paths():
    cats = c.categorize_paths(
        [
            "src/mail_sovereignty/classify.py",
            "src/mail_sovereignty/dns.py",
            "contrib/evidence/x.jsonl",
            "contrib/queue/claims/a.md",
            ".github/workflows/ci.yml",
            "data/eu_security/research/it.json",
            "kpi.json",
            "AGENTS.md",
            "tests/test_x.py",
            "scripts/x.py",
            "Makefile",
        ]
    )
    assert cats["method (classification / KPI logic)"] == [
        "src/mail_sovereignty/classify.py"
    ]
    assert cats["code (src)"] == ["src/mail_sovereignty/dns.py"]
    assert cats["data"] == ["kpi.json"]
    assert cats["other"] == ["Makefile"]
    assert len(cats) == 11


def test_numeric_delta():
    base = {"a": 1, "b": {"c": 2.5, "d": "x"}, "l": [1, 2], "gone": 3, "flag": True}
    head = {"a": 1, "b": {"c": 3.0, "d": "y"}, "l": [1, 4, 5], "new": 7, "flag": False}
    assert c.numeric_delta(base, head) == [
        ("b.c", 2.5, 3.0),
        ("gone", 3, None),
        ("l[1]", 2, 4),
        ("l[2]", None, 5),
        ("new", None, 7),
    ]
    assert c.numeric_delta(json.loads('{"x": 1}'), {"x": 1}) == []


def test_workflow_vs_stage_commands():
    wf = (
        "run: uv run python3 scripts/foo.py --x\n"
        "  # run: uv run python3 scripts/commented.py\n"
        "  uv run preprocess IT\n"
        "  uv run --with pillow python3 scripts/bar.py\n"
    )
    assert c.workflow_commands(wf) == {"foo", "bar", "preprocess"}
    stages = [{"cmd": ["uv", "run", "python3", "scripts/foo.py"]}]
    assert c.missing_stages(stages, [wf]) == {"bar", "preprocess"}
