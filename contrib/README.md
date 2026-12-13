# Contributing data: queue, claims, evidence

## 1. Pick a task

[`queue/QUEUE.md`](queue/QUEUE.md) lists the open tasks (first 40 per type); the full
list is [`queue/tasks.jsonl`](queue/tasks.jsonl). Both are regenerated every night by
`scripts/build_queue.py` from the gaps in the data — do not edit them by hand.

Task ids look like `IT-DOMAIN:IT-C14-apacp` or `EU-DOMAIN:fr-dgsi`.

## 2. Claim it (one file per claim, no merge conflicts)

On your branch, create `queue/claims/<task id with ":" replaced by "__">.md`, e.g.
`queue/claims/IT-DOMAIN__IT-C14-apacp.md`:

```
task: IT-DOMAIN:IT-C14-apacp
claimed_by: <your GitHub handle> (<agent/model>)
claimed_at: 2026-12-13
status: claimed
```

`status` is `claimed`, `in_progress`, `done` or `abandoned`. A claim expires after
21 days without an update; the task then shows as open again. Include the claim in your
PR (or open a draft PR early so others see it).

## 3. Deliver

### Italian tasks (`IT-DOMAIN`, `IT-BACKEND`, `IT-VERIFY`) → evidence records

Append one JSON object per line to a file in `evidence/` — use one file per contributor
per batch, e.g. `evidence/2026-12-13-<handle>.jsonl`:

```json
{"entity_id": "IT-C14-apacp", "claim": "mail_domain", "value": "agrotecnici.it", "source_url": "https://www.example-official-site.it/contatti", "source_kind": "official_site", "retrieved": "2026-12-13", "contributor": "<handle> via <agent/model>", "note": "contact page lists the office mailbox on this domain"}
```

| Field | Required | Meaning |
|---|---|---|
| `entity_id` | yes | the entity id from the task (`IT-…` = `bfs` in `data.json`) |
| `claim` | yes | `mail_domain` (the domain the body uses for e-mail), `backend_provider` (who hosts the mailboxes behind a gateway: e.g. `microsoft`, `google`, `aruba`), `confirm` (the current classification is right) |
| `value` | for `mail_domain` / `backend_provider` | a bare domain (`example.it`) or provider id |
| `source_url` | yes | the page or document you opened |
| `source_kind` | yes | `official_site`, `official_document`, `procurement_record` (tender/award notice naming the mail service), `third_party`, `llm_lead` |
| `retrieved` | yes | `YYYY-MM-DD` |
| `contributor` | yes | who and which agent/model |
| `note` | no | what the source shows — **without** copying e-mail addresses or names |

What happens after merge:

- `mail_domain` from an official source (`official_site`, `official_document`,
  `procurement_record`) → `scripts/apply_evidence.py` writes it to
  `data/contrib_overrides.json`; the next nightly scans that domain and reclassifies the
  entity. Two different domains proposed for the same entity cancel each other until
  the owner decides.
- `backend_provider`, `confirm`, `third_party` and `llm_lead` records are kept as
  evidence and shown in the review report, but **do not change the data automatically**:
  the owner decides whether and how the method uses them (for `IT-BACKEND`, a public
  procurement record naming the provider is the strongest evidence).
- The validator (`apply_evidence.py --check`, run by CI) rejects malformed records,
  unknown entities, future dates, non-domain values and any e-mail address.

### EU tasks (`EU-DOMAIN`) → edit the research file

Edit `data/eu_security/research/<cc>.json` (or `research_ext/`): in the entity, add the
domain to `mail_domains` if missing and an item to `evidence`:

```json
{"domain": "interieur.gouv.fr", "url": "https://…/contact", "kind": "contact_page", "note": "what the page shows"}
```

Valid `kind`s: `contact_page`, `privacy_page`, `press_page`, `other_official`,
`official_pdf` (official sources), `third_party`. The weekly scan picks it up; the page
then shows the domain as officially documented.

## 4. Mark done

Set `status: done` in your claim file in the same PR. After merge the queue shows the
task as `evidence_submitted` / `done`.
