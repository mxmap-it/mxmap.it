import datetime as dt

import pytest

from mail_sovereignty import carry_forward as cf

T = dt.date(2026, 12, 13)
PREV = {
    "bfs": "IT-1",
    "domain": "comune.x.it",
    "provider": "aruba",
    "mx": ["mx.aruba.it"],
}
CUR = {"bfs": "IT-1", "domain": "comune.x.it", "provider": "unknown", "mx": []}


class TestIsCandidate:
    def test_classified_to_unknown_same_domain(self):
        assert cf.is_candidate(PREV, CUR)

    def test_domain_normalised(self):
        assert cf.is_candidate(PREV, {**CUR, "domain": "Comune.X.it."})

    @pytest.mark.parametrize(
        "prev,cur",
        [
            (None, CUR),
            ({**PREV, "provider": "unknown"}, CUR),
            (PREV, {**CUR, "provider": "google"}),
            (PREV, {**CUR, "domain": "altro.it"}),
            (PREV, {**CUR, "domain": ""}),
        ],
    )
    def test_not_candidates(self, prev, cur):
        assert not cf.is_candidate(prev, cur)


class TestDecide:
    def test_definitive_absence_accepts_unknown(self):
        assert cf.decide(PREV, CUR, "none", T) == (CUR, "accepted_none")

    def test_transient_keeps_previous(self):
        e, act = cf.decide(PREV, CUR, "transient", T)
        assert act == "carried" and e["provider"] == "aruba"
        assert e["carried_forward"] == {
            "since": "2026-12-13",
            "checked": "2026-12-13",
            "reason": "dns_transient",
        }
        assert "carried_forward" not in PREV  # no mutation

    def test_ok_now_means_scan_failure(self):
        e, act = cf.decide(PREV, CUR, "ok", T)
        assert (
            act == "carried"
            and e["carried_forward"]["reason"] == "dns_failed_during_scan"
        )

    def test_since_is_kept_across_nights_and_expires(self):
        prev = {**PREV, "carried_forward": {"since": "2026-12-08"}}
        e, act = cf.decide(prev, CUR, "transient", T)
        assert act == "carried" and e["carried_forward"]["since"] == "2026-12-08"
        prev = {**PREV, "carried_forward": {"since": "2026-12-06"}}  # 7 days
        assert cf.decide(prev, CUR, "transient", T) == (CUR, "expired")

    def test_bad_status(self):
        with pytest.raises(ValueError):
            cf.decide(PREV, CUR, "maybe", T)


class TestIntegrity:
    def test_ok(self):
        kept, _ = cf.decide(PREV, CUR, "transient", T)
        other = {"bfs": "IT-2", "provider": "google"}
        cf.assert_integrity(
            {"IT-1": PREV, "IT-2": other},
            {"IT-1": CUR, "IT-2": other},
            {"IT-1": kept, "IT-2": other},
            {"IT-1": "carried"},
        )

    def test_fires_on_tampered_carry(self):
        kept, _ = cf.decide(PREV, CUR, "transient", T)
        kept["provider"] = "google"
        with pytest.raises(AssertionError, match="differs"):
            cf.assert_integrity(
                {"IT-1": PREV}, {"IT-1": CUR}, {"IT-1": kept}, {"IT-1": "carried"}
            )

    def test_fires_on_untracked_change_and_lost_entity(self):
        with pytest.raises(AssertionError, match="without a carry"):
            cf.assert_integrity({"IT-1": PREV}, {"IT-1": CUR}, {"IT-1": PREV}, {})
        with pytest.raises(AssertionError, match="entity set"):
            cf.assert_integrity({}, {"IT-1": CUR}, {}, {})


class _R:
    def __init__(self, outcome):
        self.outcome = outcome

    async def resolve(self, *_a, **_k):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class _MX:
    def __init__(self, h):
        self.exchange = h


async def test_mx_status():
    import dns.exception
    import dns.resolver

    from mail_sovereignty.dns import mx_status

    timeout, nx = dns.exception.Timeout(), dns.resolver.NXDOMAIN()
    assert await mx_status("x.it", [_R(timeout), _R([_MX("mx.x.it.")])]) == "ok"
    assert await mx_status("x.it", [_R(timeout), _R(nx), _R(timeout)]) == "none"
    assert await mx_status("x.it", [_R(dns.resolver.NoAnswer())]) == "none"
    assert await mx_status("x.it", [_R([_MX(".")])]) == "none"  # NULL MX
    assert (
        await mx_status("x.it", [_R(timeout), _R(dns.resolver.NoNameservers())])
        == "transient"
    )
