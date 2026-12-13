<!-- Every PR is reviewed and approved by the project owner. Fill in every section:
     this is the "rendiconto" the review starts from. An automatic report is added by
     the "PR report" workflow. Rules: AGENTS.md -->

## What this PR changes
<!-- One paragraph, answer first. Task ids from contrib/queue if any. -->

## Rendiconto
- **Type:** evidence / EU directory / code / method (classification, confidence, KPI) / docs / pipeline stage / other
- **Entities or files touched:**
- **Expected effect on the data / KPIs:**
- **Method changes:** none / describe why, tests added, docs updated

## Sources
<!-- Official URLs you opened, with date. LLM answers are leads, not sources. -->

## Verification
- [ ] `uv run pytest` green
- [ ] `uv run ruff format src tests && uv run ruff check src tests`
- [ ] `uv run python3 pipeline/run.py --restore-generated` completes
- [ ] No personal data (no e-mail addresses, names, phone numbers)
- [ ] `AGENTS.md` / `pipeline/PIPELINE.md` updated if agents or stages must work differently

## Uncertainties and what I could not verify

## Disclosure
- **Agent / model used:**
- **Human responsible:**
- **Conflicts of interest:**
