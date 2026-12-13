# Technical methodology: the data pipeline

mxmap.it is a pipeline of small stages. Each stage reads named inputs and writes named
outputs (files in this repo), so anyone can (a) re-run everything from scratch, (b)
re-run one stage, (c) replace or add a stage with their own script or AI agent.

- Machine-readable list: [`stages.json`](stages.json) — id, command, reads, writes,
  network need, whether it is in the offline default run.
- Runner: [`run.py`](run.py).
- Production order: `.github/workflows/nightly.yml` (Italy, daily 04:00 UTC) and
  `eu-security.yml` (EU Security Map, weekly). `tests/test_pipeline_stages.py` fails if a
  workflow runs a script that is not declared in `stages.json`.

```
IndicePA ─► fetch-indicepa ─► enrich-aoo-uo ─┐
contrib/evidence ─► apply-evidence ──────────┼─► preprocess (DNS) ─► postprocess ─► recover/finalize unknowns
                                             │        ─► cleanup / backfill ─► enrich-geo (ISTAT) ─► confidence
                                             │        ─► reports (confidence, anomalies, clusters) ─► validate
                                             └──────► build-frontend / public-dataset / stats / kpi / report
                                                      ─► entity-pages / og-home ─► queue ─► GitHub Pages
EU directory (data/eu_security/research*) ─► eusec-scan (DNS) ─► eusec-page / eusec-og
```

## Run it

```bash
uv run python3 pipeline/run.py --list                # stages, network needs, status
uv run python3 pipeline/run.py                       # offline: rebuild every derived artifact
                                                     #   from the committed data (same as CI smoke)
uv run python3 pipeline/run.py --restore-generated   # same, then git-restore generated files
uv run python3 pipeline/run.py --all                 # full production order incl. DNS scans (~1 h)
uv run python3 pipeline/run.py --only kpi report
uv run python3 pipeline/run.py --from confidence
```

Every run appends one line per stage to `pipeline/runs.jsonl` (local, git-ignored).
The offline run is reproducible: on unchanged inputs `kpi.json` and
`eu-security/kpi.json` come out numerically identical (only timestamps and page
`lastmod` dates move — hence `--restore-generated`).

## Stage contract (every stage, human- or agent-written)

1. **Declared I/O.** A stage writes only the outputs listed in `stages.json`. Never
   hand-edit generated files; change their inputs (seed, overrides, evidence, research
   JSON) or the code.
2. **Idempotent and resumable.** Same inputs → same outputs. DNS results are cached per
   domain (`data/dns_cache/`, 7-day TTL); long jobs checkpoint.
3. **Provenance on every record.** Source URL, date, method, confidence. LLM output is a
   lead only, verified in code or by a human before it counts.
4. **Failures are data.** Unresolvable entities stay in the data as `unknown` with a
   reason and become queue tasks; nothing is silently dropped.
5. **Resilient.** One odd entity never stops a run (`try/except` per entity, transient vs
   configuration errors distinguished). Non-essential nightly steps are
   `continue-on-error`; the site deploy never depends on a git push.
6. **If an external resource cannot be fetched, use what you had before** (owner's rule,
   2026-12-13). A failed download never stops the run and never overwrites good data:
   IndicePA unreachable → the committed seed is kept (#37); anti-shrink guards on
   geocoding; a DNS lookup that *failed* (timeout/SERVFAIL, as opposed to a definitive
   NXDOMAIN/NoAnswer) keeps the previous classification, marked `carried_forward`, for
   at most 7 days (`carry-forward` stage, #41). New stages that read external sources
   must follow the same rule.
7. **Numbers tested.** KPI/statistics stages call an `assert_integrity()` and have
   hand-computed unit tests (see `CLAUDE.md` § KPIs).
8. **Polite, passive network use.** DNS and public web pages only; ≥ 5 s per host; no
   CAPTCHA, no login, no sending mail.
9. **No personal data** in any output.
10. **Document as you go.** Adding or changing a stage: update `stages.json`, this file,
   the relevant workflow, the CI `smoke` job and `AGENTS.md` (if agents must work
   differently) in the same pull request.

## Status of stages (2026-12-13)

| Stages | Re-runnable by anyone | Note |
|---|---|---|
| apply-evidence, strip-to-it, enrich-geo, confidence, reports, validate, build-*, stats, kpi, report, entity-pages, og-*, eusec-page, queue | yes, offline | the default run |
| fetch-indicepa, enrich-aoo-uo, fetch-istat | yes, network | public open-data downloads |
| preprocess, postprocess, recover/finalize unknowns, eusec-scan | yes, network | DNS (+ public web pages for unknowns); full IT scan ≈ 1 h |
| historicize, dcat | gated | activated only at run #1 (#4) |
| indexnow | owner only | submits the live sitemap; not for contributors |

## Weekly public snapshot (replicate everything elsewhere) — #40

Every Sunday the server publishes a **complete** snapshot of all project data (DNS
evidence cache, seeds, reports, history, queue, published artifacts) as deterministic
`tar.zst` packs deduplicated by sha256 across weeks: `scripts/snapshot.py`
(build / verify / gc / index), config `pipeline/snapshot.json`, wrapper
`scripts/weekly_snapshot.sh` (25 GB free-space guard, keeps **only the latest week** —
owner's decision 2026-12-13: enough for redistribution, data history is in git —
tests before publishing). Links and replication commands: [`SNAPSHOTS.md`](../SNAPSHOTS.md).

```bash
curl -fsSLO https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap/replica.sh
bash replica.sh https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap latest ./mxmap
```

Verified 2026-12-13: replica from the public URL → 1,149 files byte-identical, then
clone at the snapshot commit + data overlay → 872 tests green, offline pipeline ok,
`kpi.json` identical to the original.

## Add your own agent or stage

1. Pick a task in `contrib/queue/QUEUE.md`, or propose a new stage in an issue.
2. Write it to obey the contract; add it to `stages.json`, the workflow and the CI smoke job.
3. Run the pipeline and open a PR with the stage entry and the documentation updates.
