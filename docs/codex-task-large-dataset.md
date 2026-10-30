# Codex task: 1-million-row company dataset

Repo: `context-selection-engine`. Read `README.md`, `docs/codex-task-database.md` and `scripts/gen_company.py` first. Git is read-only in your sandbox: do not commit; list changed files at the end. `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass. Do not ask questions; state assumptions at the end.

## Goal
A second, much larger dataset so the demo shows the engine at realistic scale: **about 1,000,000 rows in total**, with more columns per table, generated deterministically on the machine (it will be several hundred MB, so it must **not** be committed).

## 1. Generator: `scripts/gen_company_large.py`
- Stdlib only, `random.Random(42)`, deterministic. Writes `data/company_large.db` and `data/company_large/questions.json` + `traps.json`.
- Fast: batch inserts with `executemany`, one transaction per table, `PRAGMA journal_mode=OFF`, `synchronous=OFF` during generation; build FTS5 and indexes after loading. Target under 5 minutes. Print progress per table.
- Rough row counts (total about 1M):
  - `people` 20,000 · `role_history` 45,000 · `teams` 120 · `projects` 2,500 (with renames) · `tickets` 350,000 · `ticket_comments` 250,000 · `docs` 40,000 · `messages` 280,000 · `incidents` 8,000 · `releases` 6,000
- More columns, realistic types: e.g. people (`pid, name, email, role, level, team, manager_pid, location, timezone, joined, left_on, status, skills, bio`); tickets (`tid, prid, author_pid, assignee_pid, title, body, status, priority, severity, component, labels, created, updated, resolved, story_points`); docs (`did, prid, author_pid, title, body, doc_type, version, updated, superseded_by`); messages (`mid, channel, thread_id, author_pid, text, ts, reactions`); incidents and releases with their own fields. Foreign keys consistent.
- **Realistic names**: build from large first/last-name lists (several hundred each, varied cultures) so names never contain digits like "Mateo Patel 4". Duplicate full names must still happen naturally, and some are planted on purpose.
- Plant the same kinds of traps as the small set, at scale and recorded in `traps.json`: duplicate names, outdated docs contradicted by newer tickets, wrong guesses in chat by junior staff, renamed projects, role and team changes, conflicting incident write-ups, irrelevant noise.
- Indexes on every foreign key, date and status column the Standard LLM is likely to filter on, so its SQL stays fast.
- 50 gold questions in the same format as `data/company/questions.json`, covering every trap type, normal lookups, a few aggregation questions ("How many open P1 tickets does Platform have?"), 5 withheld and 5 clarify questions.

## 2. Fix the small dataset's names
In `scripts/gen_company.py`, remove digits from generated names (same realistic name lists), regenerate `data/company.db` and `data/company/questions.json`, and keep all tests passing.

## 3. Wire it in
- Dataset setting accepts `company_large` (env `CSE_DATASET`); `SQLiteConnector` works unchanged on it (add sources for `incidents`, `releases`, `ticket_comments` with good descriptions).
- The FTS search must stay fast at this size: measure the p50 and p95 of `search()` over 100 random queries and report them.
- The Standard LLM's SQL time limit must still allow reasonable indexed queries on 1M rows; if 2 s is too tight, raise it to 5 s and say so.
- `.gitignore`: `data/company_large.db` (the generator, questions and traps **are** tracked).
- UI: a small dataset selector next to the mode switch (Company · Company (1M rows)), sent with each request, remembered in localStorage, and `/api/meta` returns the examples and row counts for the active dataset. Show the total row count subtly, e.g. "1,006,620 records".
- README: how to generate the large dataset (`python scripts/gen_company_large.py`) and select it.

## 4. Verify and report
- Run the generator; report the time taken, file size and row count per table.
- Tests for the generator (small scale parameter so tests stay fast), the new sources, and the dataset switch.
- If API credits allow: `python -m cse.eval --data data/company_large --system engine llm-sql --budget 6`; report accuracy, latency, tokens and cost for both, and write it to `reports/results_large.md`.
- Final message: changed files, generation stats, search latency, eval numbers, assumptions, anything not done.
