# AGENTS.md — how AI agents (and humans) contribute to mxmap.it

mxmap.it is the data engine of the **Osservatorio Nazionale Sovranità Digitale**: it
classifies where ~23,000 Italian public bodies (and ~540 European national-security
bodies, the *EU Security Map*) keep their e-mail, using only **passive public data**
(DNS records, public web pages), and publishes the result at <https://mxmap.it>.

This file is the entry point for any agent — Claude Code, Codex, Gemini CLI, Cursor,
Copilot, Aider, an open-weight model with tools — and for the humans driving them.
**It is meant to grow:** if you find a better way for agents to work here, change this
file in the same pull request (rule 12).

One-prompt start: [`AGENT-QUICKSTART.md`](AGENT-QUICKSTART.md).

## Governance: what you may change, and how

- **You may propose changes to anything** — data, evidence, code, classification rules,
  KPI definitions, pages, docs, this file.
- **Always on a branch, always through a pull request.** Never push to `main`; never
  merge your own PR. External contributors work from a fork.
- **Every PR is approved by the project owner** (phase 1, from 2026-12-13). The owner
  reviews with a written report ("rendiconto") and an analysis before saying *go*.
  You provide the report in the PR description ([template](.github/PULL_REQUEST_TEMPLATE.md));
  the [`PR report`](.github/workflows/pr-report.yml) workflow adds an automatic one
  (changed files by category with method changes flagged, evidence validation, predicted
  effect of new domains, KPI delta).
- **Trusted maintainers** listed in [`MAINTAINERS.md`](MAINTAINERS.md) may push directly.
  Only the owner adds people to that list.

## Ground rules

1. **Passive public data only.** DNS lookups and reading public web pages. No sending
   e-mail, no SMTP probing beyond what the pipeline already does, no port scans, no
   logins, no CAPTCHA solving. Be polite: ≥ 5 s between requests to the same host,
   honour `Retry-After`. (Active verification is a separate, owner-gated design: #35.)
2. **Verify, then record.** A fact enters the data only with a source URL you actually
   opened and the date. LLM answers are *leads*: record them with
   `source_kind: "llm_lead"` — they never change the data by themselves.
3. **No personal data.** Organisation level only: give domains, never e-mail addresses,
   names or phone numbers (the validator rejects addresses).
4. **Numbers are the product.** Any statistic or KPI you add or change needs (a) unit
   tests with hand-computed expected values in `tests/` and (b) a runtime
   `assert_integrity()` called by its build script. A wrong public number is worse than a
   missing one.
5. **If an external resource cannot be fetched, use what you had before.** A failed
   download or lookup never stops the run and never replaces good data with worse data
   (see `pipeline/PIPELINE.md`, stage contract rule 6).
   **The nightly must never break.** Every script a workflow runs must be declared in
   [`pipeline/stages.json`](pipeline/stages.json) (a test enforces it) and exercised by
   the `smoke` job in `ci.yml`. New stages are resilient: one odd entity never stops the
   run.
6. **One sovereignty model.** Jurisdiction is computed only by `sovereignty_of()` /
   `material_row()` in `src/mail_sovereignty/historicize.py` (and `eu_security.py` for the
   EU map). Never re-derive it elsewhere.
7. **Method changes are welcome but explicit.** Changes to classification
   (`classify.py`, `constants.py`), confidence, or KPI logic must say *why* in the PR,
   come with tests, and update the methodology docs. The methodology freezes at run #1
   (#30): after that, method changes are versioned, never silent.
8. **Editorial line.** Neutral, citizen-protection framing; no accusations of
   institutions; small politically-sensitive segments (e.g. PA Centrale) stay out of
   headlines. See `CLAUDE.md` § "Editorial & political constraints".
9. **Format before pushing.** `uv run ruff format src tests && uv run ruff check src tests`
   (CI gates on it). Always use `uv run`, never the system Python.
10. **Don't commit regenerated artifacts.** `data.json`, `kpi.json`, `report.json`,
    `data/reports/*`, `dist/` … are rebuilt by the nightly. Run the pipeline with
    `--restore-generated` (or `git checkout` them) before committing, unless changing an
    artifact *is* the point of your PR — then say so.
11. **Disclose.** In the PR: which agent/model you used, what you verified, what you could
    not verify, any conflict of interest.
12. **Improve the method, not only the data — and document as you go.** A better source,
    script, check or prompt becomes a pipeline stage or a rule here, in the same PR. A PR
    that changes behaviour without updating `AGENTS.md` / `pipeline/PIPELINE.md` is
    incomplete.

## Repository map

| Path | What it is |
|---|---|
| `src/mail_sovereignty/` | All logic (classifier, DNS, KPIs, EU map, contrib), ruff-gated, unit-tested |
| `scripts/` | Thin CLIs, one per pipeline stage |
| `pipeline/` | `stages.json` (every stage: cmd, reads, writes, network), `run.py`, `PIPELINE.md` |
| `contrib/` | Work queue (`queue/`), claims (`queue/claims/`), evidence records (`evidence/`) — see `contrib/README.md` |
| `data/municipalities_it.json` | Italian seed from IndicePA (generated nightly) |
| `data/overrides.json`, `data/pa_manual_additions.json` | Curated corrections / bodies missing from IndicePA |
| `data/eu_security/research*/` | EU Security Map directory: one JSON per country, with per-domain evidence |
| `data.json`, `kpi.json`, `report.json` | Generated results (nightly) |
| `docs/` | `STATE.md` (resume from scratch), `ROADMAP.md`, design docs |
| `SNAPSHOTS.md` | Weekly complete public data snapshot: links + commands to replicate everything elsewhere |
| `tests/` | pytest suite (`uv run pytest`) |

## Commands

```bash
uv sync --group dev
uv run pytest                                          # all tests
uv run python3 pipeline/run.py --list                  # the stages
uv run python3 pipeline/run.py --restore-generated     # offline pipeline (= CI smoke), then clean
uv run python3 pipeline/run.py --only apply-evidence queue
uv run python3 scripts/pr_report.py --base origin/main --head HEAD --dns   # your own review report
```

## Work you can pick up

The queue is generated from the gaps in the data: [`contrib/queue/QUEUE.md`](contrib/queue/QUEUE.md).

| Task type | Deliverable |
|---|---|
| `IT-DOMAIN` — Italian body with no MX on its known domain | evidence record, `claim: mail_domain` |
| `IT-BACKEND` — mail behind a security gateway, provider unknown | evidence record, `claim: backend_provider` (owner decides) |
| `IT-VERIFY` — classified with confidence < 0.60 | evidence record, `mail_domain` / `backend_provider` / `confirm` |
| `EU-DOMAIN` — EU security body whose mail domain is only inferred | edit `data/eu_security/research*/<cc>.json`: add an `evidence` item with an official URL |

How to claim, the evidence format and what happens after merge: [`contrib/README.md`](contrib/README.md).
Bigger ideas (a new country, a new signal, a better classifier): open an issue or a PR.

## Definition of done

- `uv run pytest` green, ruff clean, `uv run python3 pipeline/run.py` completes.
- Every new or changed fact has an official source URL and the date consulted.
- Behaviour changes are documented (`AGENTS.md`, `pipeline/PIPELINE.md`, `README.md`, methodology).
- PR description follows the template (report, sources, uncertainties, model used).

## How the owner reviews (for the maintainer's agent)

For each external PR the maintainer's agent prepares the owner's decision:
read the automatic *PR report* (job summary / comment), run
`scripts/pr_report.py --dns` locally on the PR branch, spot-check at least three source
links, re-run the tests and the offline pipeline, and write a short analysis: what the
PR changes, effect on KPIs, risks (method, governance, data), recommendation
(*merge* / *changes requested* / *reject*) — then wait for the owner's *procedi*.
