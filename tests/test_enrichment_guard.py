"""Filtro dei domini di terzi negli arricchimenti (transparency-monitor#4)."""

import json
from pathlib import Path

import pytest

from mail_sovereignty.enrichment_guard import (
    is_regional_entity,
    normalize_host,
    third_party_reason,
)

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.mark.parametrize(
    "domain",
    [
        # i 9 domini sbagliati pubblicati fino al 7/12/2026
        "archive.org",
        "iea.org",
        "treccani.it",
        "librettidopera.it",
        "ufficiocamerale.it",
        "regione.calabria.it",
        # altri casi trovati nella verifica completa dei due file
        "demo.istat.it",
        "books.google.it",
        "favolefantasia.com",
        "montaltomultiservizi.tuttogare.it",
        "it.wikipedia.org",
        "www.archive.org",
        "diocesiag.pec.chiesacattolica.it",
    ],
)
def test_third_party_rejected(domain):
    assert third_party_reason(domain) is not None


@pytest.mark.parametrize(
    "domain",
    [
        "diocesi.catania.it",
        "enamspa.it",
        "comune.carlantino.fg.it",
        "provincia.ogliastra.it",
        "rai.it",
        "casaverdi.it",
        "www.silvespa.it",
    ],
)
def test_entity_domains_accepted(domain):
    assert third_party_reason(domain) is None


def test_regional_domain_only_for_regions():
    assert third_party_reason("regione.calabria.it") is not None
    assert third_party_reason("regione.calabria.it", regional_entity=True) is None
    # un terzo vero resta rifiutato anche per una Regione
    assert third_party_reason("archive.org", regional_entity=True) is not None
    assert is_regional_entity("r_lazio")
    assert is_regional_entity("regcal")
    assert is_regional_entity("xyz", "L4")
    assert not is_regional_entity("cmack", "L12")


def test_empty_and_normalize():
    assert third_party_reason("") == "dominio vuoto"
    assert normalize_host("WWW.Example.IT.") == "example.it"


@pytest.mark.parametrize(
    "fname", ["enrichment_pec_only.json", "manual_llm_enrichment.json"]
)
def test_committed_enrichments_are_verified_and_clean(fname):
    """Ogni voce dei due arricchimenti ha una fonte (evidence) o un motivo di
    rifiuto, e nessuna voce attiva punta a un dominio di terzi."""
    d = json.loads((DATA / fname).read_text(encoding="utf-8"))
    assert d
    for code, entry in d.items():
        status = entry.get("status")
        assert status in {"verified", "corrected", "rejected"}, code
        if status == "rejected":
            assert entry.get("domain") is None, code
            assert entry.get("rejected_reason"), code
            continue
        assert entry.get("evidence"), code
        assert (
            third_party_reason(
                entry["domain"], regional_entity=is_regional_entity(code)
            )
            is None
        ), (code, entry["domain"])
