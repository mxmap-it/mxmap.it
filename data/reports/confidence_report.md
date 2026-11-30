# Report Confidence — Osservatorio Sovranità PA (IT)

Livelli di confidenza della classificazione email, analitici e aggregati. Metodologia: regole ESORICS 2026 (7 regole MX/SPF/DKIM + modello DOMESTIC/FOREIGN via ASN). Anticipazione per la futura validazione via **bounce-probing**: gli enti a confidenza bassa sono i candidati prioritari.

**22935 enti** analizzati. Confidenza media **0.808** (mediana 0.9; media esclusi unknown 0.858).

## 1. Distribuzione aggregata della confidenza

| fascia | enti | % |
|---|---:|---:|
| 0.90-1.00 (molto alta) | 12090 | 52.7% |
| 0.80-0.89 (alta) | 8101 | 35.3% |
| 0.60-0.79 (media) | 1307 | 5.7% |
| 0.01-0.59 (bassa) | 114 | 0.5% |
| 0.00 (nulla / unknown) | 1323 | 5.8% |

## 2. Confidenza media per provider

| provider | enti | confidenza media | min | max |
|---|---:|---:|---:|---:|
| google | 6189 | 0.871 | 0.65 | 0.94 |
| aruba | 5092 | 0.885 | 0.40 | 0.90 |
| microsoft | 2926 | 0.923 | 0.44 | 0.98 |
| pa-contractor-private | 2414 | 0.745 | 0.40 | 0.80 |
| local-isp | 1525 | 0.801 | 0.80 | 0.90 |
| unknown | 1323 | 0.000 | 0.00 | 0.00 |
| regional-public | 897 | 0.866 | 0.80 | 0.90 |
| independent | 872 | 0.715 | 0.50 | 0.80 |
| istruzione-miur-tenant | 829 | 0.980 | 0.98 | 0.98 |
| register-it | 664 | 0.800 | 0.80 | 0.90 |
| ovh | 78 | 0.894 | 0.40 | 0.90 |
| seeweb | 73 | 0.842 | 0.80 | 0.90 |
| hetzner | 30 | 0.800 | 0.80 | 0.80 |
| ionos | 8 | 0.900 | 0.90 | 0.90 |
| infomaniak | 6 | 0.900 | 0.90 | 0.90 |
| aws | 5 | 0.860 | 0.80 | 0.90 |
| gandi | 2 | 0.900 | 0.90 | 0.90 |
| zoho | 2 | 0.900 | 0.90 | 0.90 |

## 3. Regole di confidenza attivate

| regola | enti | % |
|---|---:|---:|
| `mx_spf` | 12090 | 52.7% |
| `mx_only` | 5915 | 25.8% |
| `dom_mx_spf` | 2186 | 9.5% |
| `frgn_mx_spf` | 791 | 3.4% |
| `gateway_no_primary` | 681 | 3.0% |
| `no_mx` | 642 | 2.8% |
| `spf_gw` | 277 | 1.2% |
| `dom_mx_only` | 228 | 1.0% |
| `frgn_mx_only` | 69 | 0.3% |
| `fallback` | 43 | 0.2% |
| `dkim_gw` | 7 | 0.0% |
| `dkim_spf` | 4 | 0.0% |
| `spf_only` | 2 | 0.0% |

## 4. Giurisdizione dell'infrastruttura MX (sovranità)

Dove risiede fisicamente il server di posta in entrata (Team Cymru ASN country):

| giurisdizione | enti | % |
|---|---:|---:|
| 🇮🇹 Domestica (IT) | 10392 | 45.3% |
| Mista (IT + estero) | 238 | 1.0% |
| 🌍 Estera | 11554 | 50.4% |
| Sconosciuta | 751 | 3.3% |

**Domestic MX override** applicato a **198** enti: classificati cloud (Microsoft/Google) per segnale tenant/DKIM, ma con MX in entrata self-hosted domestico → riclassificati `independent` (il tenant cloud riflette Teams/SharePoint, non la posta).

## 5. Anticipazione bounce-probing: candidati prioritari

**114 enti** hanno confidenza < 0.60 pur essendo classificati: sono i casi dove la verifica via bounce (invio a indirizzo inesistente + analisi NDR) aggiunge più valore. Priorità per provider:

| provider | enti a bassa confidenza |
|---|---:|
| independent | 63 |
| aruba | 23 |
| pa-contractor-private | 17 |
| microsoft | 10 |
| ovh | 1 |

Per giurisdizione: unknown=46, foreign=40, domestic=28

> La validazione bounce confermerà o smentirà queste classificazioni incerte analizzando il backend MTA reale dal messaggio di ritorno, chiudendo il gap di confidenza.
