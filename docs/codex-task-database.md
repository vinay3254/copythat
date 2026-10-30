# Codex task: company database, Standard LLM (text-to-SQL) mode, mode switch, smoother UI

Work in this repo (`context-selection-engine`). Read `README.md` first: it describes the engine (`cse/`), the web server (`cse/web.py`), and the React UI (`frontend/`, built into `web/`). Python venv: `.venv/bin/python`, tests: `.venv/bin/pytest -q` (must stay green; add tests for everything new). Commit in small steps with clear messages, authored as the repo owner, **no co-author trailers**. Do not push.

## Rules
- Never put API keys in files you commit. Keys live in `.env` (gitignored). Do not print them.
- Do not change engine behaviour in `cse/pipeline.py`, `cse/scoring.py`, `cse/ranking.py`, `cse/conflicts.py` except where a step below says so.
- Never show model or vendor names (Jev, TypeSafe, OpenRouter, Gemini, GPT, Claude…) in the UI. Use "Standard LLM" and "Context Engine".
- The UI must work offline after build (no CDN assets).
- Keep `frontend/src/components/ui/ai-chat-input.tsx` as the prompt input.

## 1. Synthetic company database
Create `scripts/gen_company.py` (stdlib only, `random.Random(42)`, deterministic) that writes `data/company.db` (SQLite) and `data/company/questions.json`. Commit both the script and the generated files (the demo must not depend on generation).

Tables (all with integer primary keys and a text id like `P-0042`, `T-01234`, used for citations):
- `people(id, pid, name, role, team, manager_pid, location, joined, left_on, bio)`: ~500 people
- `role_history(id, pid, role, team, start, end)`: promotions and team moves
- `projects(id, prid, name, old_name, owner_pid, team, status, started, ended, description)`: ~80; some renamed (old_name set)
- `tickets(id, tid, prid, author_pid, assignee_pid, title, body, status, created, resolved)`: ~6,000
- `docs(id, did, prid, author_pid, title, body, updated)`: ~1,500
- `messages(id, mid, channel, author_pid, text, ts)`: ~8,000

Plant traps on purpose, each recorded so questions can use it:
- two different people with the same full name (e.g. two "Priya Sharma" in different teams)
- docs whose fact is contradicted by a newer ticket (outdated doc)
- chat messages with wrong guesses by junior people
- renamed projects (asked about by old name)
- people who changed role/team (question asks for the current one)
- irrelevant noise (lunch, office, etc.)

Add FTS5 virtual tables over the text columns of people (name, role, team, bio), projects, tickets, docs, messages.

`data/company/questions.json`: 30 questions in the same shape as `data/mock/questions.json` (`id, question, answer, gold_evidence` [text ids], `expected_action`, `query_type`). Mix: "Who is X and what did they work on?", "Who owns project Y now?", "What is the current status of Z?", questions hitting each trap, 3 not-in-the-data (withheld), 3 ambiguous (clarify, e.g. the duplicate name with no other detail).

## 2. `SQLiteConnector` (`cse/connectors/sqlite.py`)
Implements the existing `Connector` protocol (`sources()`, `search(source, query, k)`, plus a `records` dict-like lookup used by the UI/eval; make it lazy, e.g. a mapping that fetches by text id).
- Sources: `people`, `projects`, `tickets`, `docs`, `conversations` (messages), each with a clear description for source ranking.
- `search` uses FTS5 `bm25()` ranking, returns `Record`s with: text id, source, rendered text that includes resolved names/roles (join `author_pid` to people), date, `author_role` mapped to the existing role vocabulary where possible, `topic` (project id or person id, so supersession works).
- Open the DB read-only (`file:...?mode=ro`, `uri=True`).
- Settings: add `dataset: "mock" | "company"` (env `CSE_DATASET`, default `company` if `data/company.db` exists). Wire it into `cse/__main__.py`, `cse/mcp_server.py`, `cse/web.py`, and `cse/eval.py --data`.

## 3. Standard LLM mode: text-to-SQL agent (`cse/sql_agent.py`)
A baseline that represents "normal LLM over a database":
- Uses the existing `LLMClient` endpoint (`settings.llm_base_url`, `answer_model`). Add a generic `chat(messages, max_tokens)` method to `LLMClient` if needed.
- Loop up to `budget` steps: show the LLM the schema (CREATE statements + one sample row per table), the question, and previous queries/results; it replies with either `SQL: <one SELECT>` or `ANSWER: <text citing ids like [T-01234]>`.
- Execution safety: read-only connection, reject anything that is not a single `SELECT` (use `sqlite3` `set_authorizer` to deny writes/attach/pragma), `set_progress_handler` timeout (~2 s), max 50 rows returned, truncate long cells.
- Each SQL query counts as one retrieval call (same budget as the engine). Log trace events `sql` (query, rows, error, ms).
- Returns the same `Result` type (`action` "answered" or "withheld"; it never clarifies), citations validated against ids that actually appeared in its query results.
- Tests with a fake LLM: runs a SELECT, refuses `DELETE`/`DROP`/`PRAGMA`, respects budget, drops invented citations.

## 4. API (`cse/web.py`)
- `POST /api/ask` accepts `mode: "engine" | "llm_sql" | "compare"` (default `engine`). `compare` runs both in parallel threads and returns `{ engine: AskResponse, llm_sql: AskResponse }`; single modes return one `AskResponse` as today plus `mode`.
- For `llm_sql`, `AskResponse` includes `sql: {query, rows, error, ms}[]` and empty engine-only panels.
- If the question matches a gold question in the active dataset, include `gold: {expected_action, answer, correct_citations: bool}` so the UI can mark right or wrong. Use exact text match only.
- Keep existing endpoints working; update `tests/test_web.py`.

## 5. Evaluation
`cse/eval.py`: add system `llm-sql`; `--data data/company` works with the SQLite connector. Run `python -m cse.eval --data data/company --system engine llm-sql B1 --budget 6` once at the end and commit `reports/` output. If API credits run out, say so in the final message instead of committing broken numbers.

## 6. UI (`frontend/`)
Build on the current design (do not restart it). Add `motion` (Framer Motion) for animation.
- **Mode switch in the header**: a segmented control with a sliding thumb (`layoutId`): `Standard LLM` | `Context Engine` | `Compare`. Persist the choice in localStorage.
- **Compare view**: two columns side by side (stacked on mobile), each with a live elapsed-time counter while running, then the answer, outcome badge, and animated stat counters: time, queries/retrievals used, rows read, cost, citations. If `gold` is present show a clear "matches expected answer" or "differs from expected" marker with text, not only color.
- **Standard LLM details**: the details panel gets a "Queries" tab listing each SQL query (monospace, syntax-highlight-free is fine), rows returned, time, and errors.
- **Examples**: replace the 6 mock examples with 6 from `data/company/questions.json` that show the differences best (a trap question, a duplicate name, an outdated doc, a not-in-the-data one). Serve them from `/api/meta`.
- **Smoother motion**: spring transitions (stiffness ~300, damping ~30) for the panel and new messages; answer text revealed word by word (~15 ms per word, respecting `prefers-reduced-motion`); loading shimmer that names the stage; number count-up for stats; layout animations when the compare columns appear. Keep transitions under 300 ms and never block input.
- `npm run build` must pass with zero TypeScript errors and write `../web`.

## Done when
- `.venv/bin/pytest -q` passes (new tests included).
- `cd frontend && npm run build` passes.
- `python -m cse.web`, then in the browser: the mode switch works; Compare shows both answers for "Who is <a person> and what did they work on?"; the Queries tab shows the SQL the Standard LLM ran.
- Final message lists what was built, the eval numbers, anything not done, and any assumptions.
