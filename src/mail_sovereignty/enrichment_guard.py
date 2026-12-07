"""Filtro dei domini di terzi negli arricchimenti non riproducibili.

Gli arricchimenti `data/enrichment_pec_only.json` (Wikidata / Wikipedia /
DuckDuckGo) e `data/manual_llm_enrichment.json` (sessione LLM) proponevano a
volte il dominio di un *terzo* al posto di quello dell'ente: la pagina citata
da Wikipedia (archive.org, treccani.it, books.google.it), un aggregatore di
dati camerali (ufficiocamerale.it), il sito della Regione per una comunità
montana, una piattaforma di e-procurement (tuttogare.it). Quei domini hanno MX
validi, quindi passavano la verifica e finivano pubblicati come posta dell'ente
(assessment del 2/12/2026, mxmap-it/transparency-monitor#4).

`third_party_reason()` rifiuta questi domini *alla fonte*: lo usano sia chi
produce gli arricchimenti (`scripts/enrich_pec_only.py`) sia chi li carica
(`scripts/fetch_indicepa.py`), così una voce sbagliata non entra nel seed
anche se qualcuno la riscrive a mano nel JSON.

Logica pura, senza I/O; test in tests/test_enrichment_guard.py.
"""

from __future__ import annotations

import re

# Domini registrabili (o host esatti) di terzi che non sono MAI il dominio di
# posta di un ente pubblico censito in IndicePA. Si confronta l'host e ogni
# suo suffisso di dominio (quindi "it.wikipedia.org" cade su "wikipedia.org").
THIRD_PARTY_DOMAINS: dict[str, str] = {
    # archivi, enciclopedie, libri
    "archive.org": "archivio web (Internet Archive)",
    "wikipedia.org": "enciclopedia",
    "wikimedia.org": "enciclopedia",
    "wikidata.org": "enciclopedia",
    "treccani.it": "enciclopedia",
    "books.google.it": "libri",
    "books.google.com": "libri",
    "google.it": "motore di ricerca",
    "google.com": "motore di ricerca",
    "librettidopera.it": "sito tematico citato da Wikipedia",
    "favolefantasia.com": "sito tematico citato da Wikipedia",
    "iea.org": "organizzazione internazionale citata da Wikipedia",
    # statistiche e anagrafi di terzi
    "istat.it": "ISTAT (statistiche, non è l'ente)",
    "tuttitalia.it": "aggregatore di dati sui comuni",
    "comuni-italiani.it": "aggregatore di dati sui comuni",
    "italia.indettaglio.it": "aggregatore di dati sui comuni",
    # aggregatori camerali e di dati d'impresa
    "ufficiocamerale.it": "aggregatore di dati camerali",
    "registroimprese.it": "registro delle imprese",
    "atoka.io": "aggregatore di dati d'impresa",
    "reportaziende.it": "aggregatore di dati d'impresa",
    "informazione-aziende.it": "aggregatore di dati d'impresa",
    "aziende.it": "aggregatore di dati d'impresa",
    "paginegialle.it": "elenco commerciale",
    "dnb.com": "aggregatore di dati d'impresa",
    "creditsafe.com": "aggregatore di dati d'impresa",
    # piattaforme condivise da molti enti
    "tuttogare.it": "piattaforma di e-procurement condivisa",
    "chiesacattolica.it": "piattaforma CEI condivisa da tutte le diocesi",
    # social
    "facebook.com": "social network",
    "instagram.com": "social network",
    "linkedin.com": "social network",
    "youtube.com": "social network",
    "twitter.com": "social network",
    "x.com": "social network",
}

# Dominio di una Regione (regione.calabria.it, regione.lazio.it, …): è il
# dominio giusto solo per la Regione stessa e i suoi uffici, non per un ente
# locale (comunità montana, unione, comune) che si trova sul suo territorio.
REGIONAL_DOMAIN_RE = re.compile(r"(^|\.)regione\.[a-z-]+\.it$")


def _suffixes(host: str) -> list[str]:
    labels = host.split(".")
    return [".".join(labels[i:]) for i in range(len(labels) - 1)]


def normalize_host(domain: str) -> str:
    h = (domain or "").strip().lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    return h


def third_party_reason(domain: str, *, regional_entity: bool = False) -> str | None:
    """Motivo per cui `domain` è di un terzo, oppure None se ammissibile.

    `regional_entity` = True quando l'ente è la Regione (o un suo ufficio):
    solo allora un dominio regione.<x>.it è accettabile.
    """
    host = normalize_host(domain)
    if not host:
        return "dominio vuoto"
    for suf in _suffixes(host):
        if suf in THIRD_PARTY_DOMAINS:
            return f"dominio di terzi: {suf} ({THIRD_PARTY_DOMAINS[suf]})"
    if not regional_entity and REGIONAL_DOMAIN_RE.search(host):
        return "dominio della Regione usato per un ente non regionale"
    return None


def is_regional_entity(codice_ipa: str, codice_categoria: str | None = None) -> bool:
    """True per le Regioni (categoria IndicePA L4 o codice IPA r_* / regcal)."""
    if (codice_categoria or "").strip().upper() == "L4":
        return True
    c = (codice_ipa or "").strip().lower()
    return c.startswith("r_") or c == "regcal"
