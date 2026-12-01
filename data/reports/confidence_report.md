# Report Confidence — Osservatorio Sovranità PA (IT)

Livelli di confidenza della classificazione email, analitici e aggregati. Metodologia: regole ESORICS 2026 (7 regole MX/SPF/DKIM + modello DOMESTIC/FOREIGN via ASN). Anticipazione per la futura validazione via **bounce-probing**: gli enti a confidenza bassa sono i candidati prioritari.

**22934 enti** analizzati. Confidenza media **0.809** (mediana 0.9; media esclusi unknown 0.858).

## 1. Distribuzione aggregata della confidenza

| fascia | enti | % |
|---|---:|---:|
| 0.90-1.00 (molto alta) | 12116 | 52.8% |
| 0.80-0.89 (alta) | 8090 | 35.3% |
| 0.60-0.79 (media) | 1304 | 5.7% |
| 0.01-0.59 (bassa) | 116 | 0.5% |
| 0.00 (nulla / unknown) | 1308 | 5.7% |

## 2. Confidenza media per provider

| provider | enti | confidenza media | min | max |
|---|---:|---:|---:|---:|
| google | 6197 | 0.871 | 0.44 | 0.94 |
| aruba | 5104 | 0.884 | 0.40 | 0.90 |
| microsoft | 2943 | 0.923 | 0.44 | 0.98 |
| pa-contractor-private | 2404 | 0.744 | 0.40 | 0.80 |
| local-isp | 1542 | 0.801 | 0.80 | 0.90 |
| unknown | 1308 | 0.000 | 0.00 | 0.00 |
| regional-public | 901 | 0.866 | 0.80 | 0.90 |
| independent | 844 | 0.715 | 0.50 | 0.80 |
| istruzione-miur-tenant | 821 | 0.980 | 0.98 | 0.98 |
| register-it | 665 | 0.800 | 0.80 | 0.90 |
| ovh | 78 | 0.894 | 0.40 | 0.90 |
| seeweb | 74 | 0.842 | 0.80 | 0.90 |
| hetzner | 30 | 0.800 | 0.80 | 0.80 |
| ionos | 8 | 0.900 | 0.90 | 0.90 |
| infomaniak | 6 | 0.900 | 0.90 | 0.90 |
| aws | 5 | 0.860 | 0.80 | 0.90 |
| gandi | 2 | 0.900 | 0.90 | 0.90 |
| zoho | 2 | 0.900 | 0.90 | 0.90 |

## 3. Regole di confidenza attivate

| regola | enti | % |
|---|---:|---:|
| `mx_spf` | 12116 | 52.8% |
| `mx_only` | 5935 | 25.9% |
| `dom_mx_spf` | 2155 | 9.4% |
| `frgn_mx_spf` | 784 | 3.4% |
| `gateway_no_primary` | 682 | 3.0% |
| `no_mx` | 626 | 2.7% |
| `spf_gw` | 288 | 1.3% |
| `dom_mx_only` | 225 | 1.0% |
| `frgn_mx_only` | 69 | 0.3% |
| `fallback` | 47 | 0.2% |
| `dkim_gw` | 7 | 0.0% |

## 4. Giurisdizione dell'infrastruttura MX (sovranità)

Dove risiede fisicamente il server di posta in entrata (Team Cymru ASN country):

| giurisdizione | enti | % |
|---|---:|---:|
| 🇮🇹 Domestica (IT) | 10412 | 45.4% |
| Mista (IT + estero) | 243 | 1.1% |
| 🌍 Estera | 11575 | 50.5% |
| Sconosciuta | 704 | 3.1% |

**Domestic MX override** applicato a **203** enti: classificati cloud (Microsoft/Google) per segnale tenant/DKIM, ma con MX in entrata self-hosted domestico → riclassificati `independent` (il tenant cloud riflette Teams/SharePoint, non la posta).

## 5. Anticipazione bounce-probing: candidati prioritari

**116 enti** hanno confidenza < 0.60 pur essendo classificati: sono i casi dove la verifica via bounce (invio a indirizzo inesistente + analisi NDR) aggiunge più valore. Priorità per provider:

| provider | enti a bassa confidenza |
|---|---:|
| independent | 63 |
| aruba | 23 |
| pa-contractor-private | 20 |
| microsoft | 8 |
| ovh | 1 |
| google | 1 |

Per giurisdizione: foreign=42, unknown=40, domestic=34

> La validazione bounce confermerà o smentirà queste classificazioni incerte analizzando il backend MTA reale dal messaggio di ritorno, chiudendo il gap di confidenza.
