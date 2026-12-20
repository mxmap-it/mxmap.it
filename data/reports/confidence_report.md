# Report Confidence — Osservatorio Sovranità PA (IT)

Livelli di confidenza della classificazione email, analitici e aggregati. Metodologia: regole ESORICS 2026 (7 regole MX/SPF/DKIM + modello DOMESTIC/FOREIGN via ASN). Anticipazione per la futura validazione via **bounce-probing**: gli enti a confidenza bassa sono i candidati prioritari.

**22937 enti** analizzati. Confidenza media **0.809** (mediana 0.9; media esclusi unknown 0.858).

## 1. Distribuzione aggregata della confidenza

| fascia | enti | % |
|---|---:|---:|
| 0.90-1.00 (molto alta) | 12163 | 53.0% |
| 0.80-0.89 (alta) | 8036 | 35.0% |
| 0.60-0.79 (media) | 1300 | 5.7% |
| 0.01-0.59 (bassa) | 126 | 0.5% |
| 0.00 (nulla / unknown) | 1312 | 5.7% |

## 2. Confidenza media per provider

| provider | enti | confidenza media | min | max |
|---|---:|---:|---:|---:|
| google | 6220 | 0.871 | 0.44 | 0.94 |
| aruba | 5104 | 0.885 | 0.40 | 0.90 |
| microsoft | 2969 | 0.923 | 0.44 | 0.98 |
| pa-contractor-private | 2389 | 0.744 | 0.40 | 0.80 |
| local-isp | 1538 | 0.801 | 0.80 | 0.90 |
| unknown | 1312 | 0.000 | 0.00 | 0.00 |
| regional-public | 894 | 0.866 | 0.80 | 0.90 |
| independent | 839 | 0.713 | 0.50 | 0.80 |
| istruzione-miur-tenant | 807 | 0.980 | 0.98 | 0.98 |
| register-it | 661 | 0.800 | 0.80 | 0.90 |
| ovh | 78 | 0.894 | 0.40 | 0.90 |
| seeweb | 73 | 0.841 | 0.80 | 0.90 |
| hetzner | 30 | 0.800 | 0.80 | 0.80 |
| ionos | 8 | 0.900 | 0.90 | 0.90 |
| infomaniak | 6 | 0.900 | 0.90 | 0.90 |
| aws | 5 | 0.860 | 0.80 | 0.90 |
| gandi | 2 | 0.900 | 0.90 | 0.90 |
| zoho | 2 | 0.900 | 0.90 | 0.90 |

## 3. Regole di confidenza attivate

| regola | enti | % |
|---|---:|---:|
| `mx_spf` | 12163 | 53.0% |
| `mx_only` | 5903 | 25.7% |
| `dom_mx_spf` | 2133 | 9.3% |
| `frgn_mx_spf` | 784 | 3.4% |
| `gateway_no_primary` | 684 | 3.0% |
| `no_mx` | 628 | 2.7% |
| `spf_gw` | 292 | 1.3% |
| `dom_mx_only` | 218 | 1.0% |
| `frgn_mx_only` | 77 | 0.3% |
| `fallback` | 49 | 0.2% |
| `dkim_gw` | 6 | 0.0% |

## 4. Giurisdizione dell'infrastruttura MX (sovranità)

Dove risiede fisicamente il server di posta in entrata (Team Cymru ASN country):

| giurisdizione | enti | % |
|---|---:|---:|
| 🇮🇹 Domestica (IT) | 10366 | 45.2% |
| Mista (IT + estero) | 241 | 1.1% |
| 🌍 Estera | 11621 | 50.7% |
| Sconosciuta | 709 | 3.1% |

**Domestic MX override** applicato a **204** enti: classificati cloud (Microsoft/Google) per segnale tenant/DKIM, ma con MX in entrata self-hosted domestico → riclassificati `independent` (il tenant cloud riflette Teams/SharePoint, non la posta).

## 5. Anticipazione bounce-probing: candidati prioritari

**126 enti** hanno confidenza < 0.60 pur essendo classificati: sono i casi dove la verifica via bounce (invio a indirizzo inesistente + analisi NDR) aggiunge più valore. Priorità per provider:

| provider | enti a bassa confidenza |
|---|---:|
| independent | 71 |
| aruba | 23 |
| pa-contractor-private | 21 |
| microsoft | 9 |
| ovh | 1 |
| google | 1 |

Per giurisdizione: foreign=45, unknown=45, domestic=36

> La validazione bounce confermerà o smentirà queste classificazioni incerte analizzando il backend MTA reale dal messaggio di ritorno, chiudendo il gap di confidenza.
