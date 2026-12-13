# Connect your AI agent in one step

Give your agent (Claude Code, Codex, Gemini CLI, Cursor, Copilot, Aider, an open-weight
model with tools…) this prompt:

> Fork and clone https://github.com/mxmap-it/mxmap.it, run `uv sync --group dev`, and read
> `AGENTS.md`, `pipeline/PIPELINE.md` and `contrib/README.md`. Pick one open task from
> `contrib/queue/QUEUE.md` that fits my skills or country (ask me if unsure), claim it on a
> new branch as described, and do it: find the answer on an **official source you actually
> open**, using only public, passive data (no e-mails sent, no logins, ≥ 5 s between
> requests to the same site), and record it in the required format with URL and date —
> never personal data. Record what you could not verify. Run `uv run pytest` and
> `uv run python3 pipeline/run.py --restore-generated`, then open a pull request filling in
> the template (what you changed, sources, uncertainties, which model you are). If you
> improved how agents should work here, also update `AGENTS.md` and the methodology files
> in the same pull request.

That is all. The project owner reviews every pull request with an automatic report; the
queue regenerates every night from the data, so whatever gaps remain become the next
agent's tasks.
