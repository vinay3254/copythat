# Context Selection Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a skeleton engine that, given a question, ranks sources, retrieves under a budget, scores and calibrates evidence, handles conflicts, gaps, and ambiguity, and answers with citations. It must beat a uniform baseline on mock data before the hackathon.

**Architecture:** Jev (`typesafe/jev-1.13`, OpenRouter decisions API) makes every decision: ambiguity, source usefulness, relevance, directness, conflict, and sufficiency. Code rules supply authority and freshness. A logistic combiner turns the four features into a calibrated `p_support`. An LLM only writes the final cited answer. Every decision is appended to an event-stream trace. Connectors sit behind one interface (mock, sandbox, MCP), so the pipeline never changes when the data source changes.

**Tech Stack:** Python 3.12, httpx, pydantic v2, rank-bm25, scikit-learn, matplotlib, mcp (FastMCP), python-dotenv, pytest.

**Spec:** `README.md` (sections 1–9 are the design; requirement IDs R1–R7, S1–S7, E1–E5, X1–X4 are referenced below).

## Global Constraints

- Python 3.12 virtualenv at `.venv`; dependencies are pinned only by the floors in `requirements.txt`.
- Jev calls go to `POST {base_url}/alpha/decisions` with `base_url = https://openrouter.ai/api`. Never call Jev on `/chat/completions`.
- Jev question shapes: `noul` → `instructions`; `choice` → `instructions` plus `criteria: dict[str, str]`; `score` → `instructions` plus `criteria: list[str]` (ordered levels, returns expected level).
- The API key comes only from `OPENROUTER_API_KEY` (env or `.env`). `.env` is never committed.
- Budget value **and unit** are configurable: `budget_unit = "calls" | "tokens" | "both"`, default `"calls"` (assumption until organizers confirm, README "Assumptions"). Source discovery (`sources()`, MCP `list_tools`) is never counted. Tokens are counted as `len(record.text) // 4` per returned record.
- Every system in the evaluation (B0, B1, heuristic engine, engine) runs under the **same** budget value and unit.
- Unit tests never hit the network. They use `FakeJev` and `FakeLLM`. Live tests are marked `@pytest.mark.live` and skip without a key.
- Commits are authored by the repo owner only, with no co-author trailers (owner's instruction).
- Every value called a "probability" in output or reports must have a calibration row in `reports/calibration.md` (S7): source usefulness, ambiguity, evidence support, sufficiency, underspecification. Contradiction strength is called a "score".
- All Jev calls go through the `Decider` protocol, so `HeuristicDecider` can replace `JevClient` without other changes (S8).

## Review Focus

- **Jev or LLM API failure (timeout, 429, 5xx, malformed JSON):** the engine must not crash; it retries twice, then falls back to neutral values (noul 0.5, score midpoint) and logs a `fallback` event. Test: Task 3 `test_decide_falls_back_after_retries`.
- **Search returns nothing for every source:** the engine withholds with "no evidence found", without inventing an answer. Test: Task 9 `test_withholds_when_no_evidence`.
- **Budget of 0 or 1:** a budget of 0 withholds immediately; a budget of 1 makes exactly one call. Test: Task 2 `test_budget_zero_blocks_first_call`, Task 9 `test_budget_one_single_call`.
- **LLM cites IDs that were not in the evidence:** invalid citations are dropped, and an answer left with zero valid citations is downgraded to `withheld`. Test: Task 4 `test_invalid_citations_dropped`.
- **Records with no date or no author role:** freshness falls back to 0.5, authority to the source prior; nothing raises. Test: Task 6 `test_missing_date_and_role_defaults`.

---

## File Structure

| File | Responsibility |
|---|---|
| `cse/types.py` | `Source`, `Record`, `Evidence`, `Result` models *(written)* |
| `cse/config.py` | `Settings` dataclass, env loading *(written)* |
| `cse/trace.py` | `Trace` event stream, `save`, `load` *(written)* |
| `cse/search.py` | `tokenize`, `BM25Index` *(written)* |
| `cse/connectors/base.py` | `Connector` protocol |
| `cse/connectors/budget.py` | `BudgetedConnector`, `BudgetExceeded` |
| `cse/connectors/mock.py` | `MockConnector` reading `data/mock/*.json` |
| `cse/connectors/sandbox.py` | `SandboxConnector` stub for organizer API |
| `cse/connectors/mcp_client.py` | `MCPConnector` over stdio MCP servers |
| `cse/jev.py` | `Decider` protocol, `JevClient`, `FakeJev` |
| `cse/heuristic.py` | `HeuristicDecider` (rule-based Decider for the Jev comparison) |
| `cse/llm.py` | `LLMClient`, `FakeLLM`, `parse_citations` |
| `cse/ranking.py` | `check_ambiguity`, `rank_sources` |
| `cse/scoring.py` | `freshness`, `mark_superseded`, `authority`, `score_evidence` |
| `cse/calibrate.py` | `Combiner`, `brier`, `ece`, `reliability_plot` |
| `cse/conflicts.py` | `find_conflicts`, `resolve` |
| `cse/pipeline.py` | `Engine.run` |
| `cse/baseline.py` | `NaiveBaseline` (B0), `make_b1` (B1) |
| `cse/eval.py` | metrics, `main` CLI |
| `cse/mcp_server.py` | FastMCP server exposing the engine |
| `scripts/serve_sandbox_mcp.py` | wrap one source as an MCP server |
| `data/mock/records.json`, `data/mock/questions.json`, `data/mock/sources.json` | mock dataset |
| `tests/test_*.py` | one test file per module |

---

### Task 1: Environment and foundation tests

**Files:**
- Create: `tests/test_foundation.py`, `tests/conftest.py`, `pytest.ini`
- Existing: `cse/types.py`, `cse/config.py`, `cse/trace.py`, `cse/search.py`, `cse/__init__.py`, `cse/connectors/__init__.py`

**Interfaces:**
- Produces: `Source.describe() -> str`, `Record.render() -> str`, `Evidence.features() -> list[float]` (order: relevance/3, directness/3, authority, freshness), `Trace(question, system).add(kind, **data)`, `Trace.of_type(kind)`, `Trace.save(dir) -> Path`, `BM25Index(records).search(query, k) -> list[Record]`.

- [ ] **Step 1:** Create `.venv` (`uv venv .venv --python 3.12`) and install `requirements.txt` (`UV_HTTP_TIMEOUT=300 uv pip install --python .venv/bin/python -r requirements.txt`). Expected: `python -c "import mcp, sklearn, rank_bm25"` exits 0.
- [ ] **Step 2:** Write `pytest.ini` registering marker `live`, and `tests/conftest.py` with fixture `records()` returning 4 `Record`s across 2 sources.
- [ ] **Step 3: Write tests**
  - `test_record_render_includes_id_and_date`: `"[T-1]" in r.render()` and `"2026-10-01" in r.render()`
  - `test_trace_events_sequenced`: after two `add` calls, `[e["seq"] for e in t.events] == [0, 1]`; `t.save(tmp_path).exists()`
  - `test_bm25_ranks_matching_record_first`: query `"login timeout"` returns the login record first; a query with no matches returns `[]`
- [ ] **Step 4:** Run `.venv/bin/pytest tests/test_foundation.py -v`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: foundation types, config, trace, BM25 search`.

### Task 2: Connectors (base, budget, mock) and mock dataset

**Files:**
- Create: `cse/connectors/base.py`, `cse/connectors/budget.py`, `cse/connectors/mock.py`, `data/mock/sources.json`, `data/mock/records.json`, `data/mock/questions.json`
- Test: `tests/test_connectors.py`

**Interfaces:**
- Produces:
  - `class Connector(Protocol): def sources(self) -> list[Source]; def search(self, source: str, query: str, k: int) -> list[Record]`
  - `class BudgetExceeded(Exception)`
  - `BudgetedConnector(inner: Connector, limit: int, unit: str = "calls", token_limit: int | None = None, trace: Trace | None = None)` with `.calls: int`, `.tokens: int`, `.exhausted -> bool`, `.search(...)`. `search` raises `BudgetExceeded` when the budget is already exhausted before the call; with `unit="tokens"`, the returned records are truncated so `tokens` never exceeds the limit. It logs a `retrieve` event `{source, query, k, returned: [ids], calls, tokens}`. `.sources()` is passed through uncounted.
  - `MockConnector(data_dir: Path = Path("data/mock"))`
  - `questions.json` item: `{"id", "question", "answer", "gold_evidence": [ids], "expected_action": "answered"|"clarify"|"withheld", "query_type"}`

Mock dataset contents (pinned):
- 3 sources: `docs`, `conversations`, `tickets`, with distinct descriptions and `authority_prior` 0.9, 0.5, 0.8
- About 30 records, including at least: 2 **outdated** records superseded by newer ones on the same `topic`; 2 **contradicting** pairs; 6 **irrelevant** distractors; author roles from {`lead_engineer`, `pm`, `engineer`, `support`, `intern`}
- 9 questions: 5 answerable (each with gold evidence in exactly 1–2 sources), 1 needing conflict resolution, 1 unanswerable (`expected_action: withheld`), 1 ambiguous before retrieval (`expected_action: clarify`, e.g. "Is it fixed?"), and 1 underspecified only after retrieval (`expected_action: clarify`; two records describe different things with the same name, e.g. two services called "Atlas")

- [ ] **Step 1: Write tests**
  - `test_mock_has_three_sources`: `{s.name for s in MockConnector().sources()} == {"docs","conversations","tickets"}`
  - `test_budget_counts_and_blocks`: limit 2 allows two searches; the third raises `BudgetExceeded`; `.calls == 2`
  - `test_token_budget_truncates`: `unit="tokens"`, `token_limit=50` means total tokens of the returned records stay ≤ 50
  - `test_budget_zero_blocks_first_call`: limit 0 raises on the first `search`
  - `test_sources_not_counted`: calling `.sources()` leaves `.calls == 0`
  - `test_retrieve_events_logged`: after one search, `trace.of_type("retrieve")[0]["source"] == "tickets"`
  - `test_questions_reference_existing_records`: every `gold_evidence` id exists in `records.json`
- [ ] **Step 2:** Run the tests; expect FAIL (imports missing).
- [ ] **Step 3:** Implement the three modules and the dataset (MockConnector builds one `BM25Index` per source).
- [ ] **Step 4:** Run the tests; expect PASS.
- [ ] **Step 5:** Commit `feat: connector interface, budget wrapper, mock dataset`.

### Task 3: Jev client

**Files:**
- Create: `cse/jev.py`
- Test: `tests/test_jev.py`

**Interfaces:**
- Produces:
  - `class Decider(Protocol): cost_usd: float; def decide(self, state, questions, trace=None, purpose="") -> dict[str, dict]`
  - Question dicts may carry a `"meta"` key (structured inputs such as `query`, `text`, `source_desc`) used only by `HeuristicDecider`; `JevClient` strips `meta` before sending
  - `JevClient(settings: Settings, http: httpx.Client | None = None)`
  - `.decide(state: str | dict | list, questions: dict[str, dict], trace: Trace | None = None, purpose: str = "") -> dict[str, dict]`: returns `answers` keyed by question name. It logs a `jev` event `{purpose, questions: names, answers, cost}` and accumulates `.cost_usd`.
  - Helpers that build question dicts: `noul(instructions, meta=None) -> dict`, `choice(instructions, criteria: dict[str,str], meta=None) -> dict`, `score(instructions, levels: list[str], meta=None) -> dict`
  - `FakeJev(rules: Callable[[str, dict], dict])`: same `.decide` signature; `rules(name, question) -> answer dict`; `.calls: list` for assertions
- Retry: up to 2 retries on timeout, 429, 5xx, or invalid JSON (backoff 0.5 s, 1 s). On final failure, return a fallback answer per question: noul `{"type":"noul","noul":0.5}`; choice uniform probabilities with the first key as `choice`; score the midpoint level. Log a `fallback` event.

- [ ] **Step 1: Write tests** (use `httpx.MockTransport`)
  - `test_decide_posts_to_decisions_endpoint`: request URL ends with `/alpha/decisions`; body has `model`, `state`, `questions`
  - `test_decide_returns_answers_and_tracks_cost`: mocked response `{"answers":{"q":{"type":"noul","noul":0.81}},"usage":{"cost":0.00001}}` gives `answers["q"]["noul"] == 0.81` and `client.cost_usd == 0.00001`
  - `test_decide_falls_back_after_retries`: the transport always returns 500, so the result is `{"q":{"type":"noul","noul":0.5}}`, there are 3 requests, and the trace has 1 `fallback` event
  - `test_helpers_build_correct_shapes`: `score("x", ["a","b"])["criteria"] == ["a","b"]`; `choice(...)["criteria"]` is a dict
  - `test_meta_not_sent`: a question with `meta` is posted without a `meta` key
  - `test_live_noul` (`@pytest.mark.live`): a real call returns a float between 0 and 1
- [ ] **Step 2:** Run the tests; expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `.venv/bin/pytest tests/test_jev.py -v -m "not live"`; expect PASS.
- [ ] **Step 5:** Commit `feat: Jev decisions client with retries and fallback`.

### Task 4: LLM answer client

**Files:**
- Create: `cse/llm.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces:
  - `parse_citations(text: str, allowed: set[str]) -> list[str]`: finds `[ID]` tokens and keeps only IDs in `allowed`, in order of first appearance and de-duplicated
  - `LLMClient(settings, http=None).answer(question: str, evidence: list[Evidence], note: str = "") -> tuple[str, list[str]]`: posts to `{base_url}/v1/chat/completions` with `settings.answer_model`. The system prompt requires: use only the given evidence, cite each claim as `[ID]`, and say "insufficient evidence" if unsupported. `note` carries conflict context. Returns the text and the valid citations.
  - `FakeLLM(reply: Callable[[str, list[Evidence], str], str])`, same `.answer` signature
- Same retry policy as Task 3. On final failure, return `("", [])`.

- [ ] **Step 1: Write tests**
  - `test_parse_citations_keeps_order_and_dedupes`: `"A [T-1] B [D-2] [T-1]"` gives `["T-1","D-2"]`
  - `test_invalid_citations_dropped`: `"[X-9] and [T-1]"` with allowed `{"T-1"}` gives `["T-1"]`
  - `test_answer_uses_chat_endpoint`: MockTransport asserts the URL ends with `/v1/chat/completions` and the evidence IDs appear in the prompt
- [ ] **Step 2:** Run the tests; expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests; expect PASS.
- [ ] **Step 5:** Commit `feat: LLM answer client with citation validation`.

### Task 5: Ambiguity check and source ranking (R2)

**Files:**
- Create: `cse/ranking.py`
- Test: `tests/test_ranking.py`

**Interfaces:**
- Consumes: `JevClient.decide`, `noul`, `Source.describe`, `Trace`
- Produces:
  - `check_ambiguity(jev, query: str, trace) -> float`: one `noul`, logs an `ambiguity` event `{p_ambiguous}`
  - Every question built here passes `meta={"query": ..., "source_desc": ...}` (or `{"query": ...}` for ambiguity) for the heuristic decider
  - `rank_sources(jev, query: str, sources: list[Source], trace) -> list[tuple[Source, float]]`: **one** Jev call. `state` = query plus every `source.describe()`, with one `noul` per source named `src_<name>`. Sorted descending. Logs a `rank` event `[{source, p_useful}]`.

- [ ] **Step 1: Write tests** (FakeJev)
  - `test_rank_sources_single_call_sorted`: FakeJev gives tickets 0.8, docs 0.1, conversations 0.5, so the result order is `["tickets","conversations","docs"]` and `len(fake.calls) == 1`
  - `test_rank_state_contains_source_descriptions`: the recorded call's state contains each source's description (R2)
  - `test_ambiguity_logged`: the trace has an `ambiguity` event with `p_ambiguous`
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: ambiguity check and query-aware source ranking`.

### Task 6: Evidence scoring (R4)

**Files:**
- Create: `cse/scoring.py`
- Test: `tests/test_scoring.py`

**Interfaces:**
- Consumes: `Record`, `Evidence`, `Source`, `Settings`, `JevClient`, `score`
- Produces:
  - `freshness(d: date | None, today: date, half_life_days: float) -> float`: `0.5 ** (age_days / half_life)`, or 0.5 if `d` is None
  - `mark_superseded(evidence: list[Evidence], penalty: float) -> None`: for records sharing a non-null `topic`, every older one gets `superseded_by = newest.id` and `freshness *= penalty`
  - `ROLE_WEIGHT = {"lead_engineer":1.0,"pm":0.9,"engineer":0.8,"support":0.6,"intern":0.4}`; `authority(record, source) -> float = source.authority_prior * ROLE_WEIGHT.get(role, 0.75)`
  - `score_evidence(jev, query, records: list[Record], sources: dict[str, Source], settings, today: date, trace) -> list[Evidence]`: **one** Jev call holding two `score` questions per record (each with `meta={"query":..., "text": record.text}`) (`rel_<i>` with levels `["off-topic","mentions topic","related","highly relevant"]`, `dir_<i>` with levels `["no answer","mentions topic","partial answer","direct answer"]`). Then compute authority and freshness, then supersession. Logs a `score` event per record.

- [ ] **Step 1: Write tests**
  - `test_freshness_half_life`: an age equal to the half-life gives 0.5 (±1e-9); age 0 gives 1.0
  - `test_mark_superseded_penalizes_older`: two records with the same topic, so the older one gets `superseded_by == newer.id` and its freshness drops by `penalty`
  - `test_authority_role_weighting`: lead_engineer on a 0.8-prior source gives 0.8
  - `test_missing_date_and_role_defaults`: freshness is 0.5 and authority is `prior * 0.75`
  - `test_score_evidence_single_jev_call`: 3 records lead to `len(fake.calls) == 1` and 6 questions in that call
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: evidence scoring with freshness, supersession, authority`.

### Task 7: Calibrated combiner and metrics (S7)

**Files:**
- Create: `cse/calibrate.py`
- Test: `tests/test_calibrate.py`

**Interfaces:**
- Produces:
  - `Combiner(weights: list[float] | None = None, bias: float = -2.0)`: default weights `[2.0, 2.5, 1.0, 1.0]` (a hand prior used before fitting). `.predict(ev: Evidence) -> float` (sigmoid). `.fit(X: list[list[float]], y: list[int]) -> Combiner` (sklearn `LogisticRegression`). `.save(path)` and `Combiner.load(path)` as JSON.
  - `brier(p: list[float], y: list[int]) -> float`
  - `ece(p, y, bins: int = 10) -> float` (equal-width bins, weighted by bin size)
  - `reliability_plot(p, y, path: Path, title: str) -> Path`

- [ ] **Step 1: Write tests**
  - `test_brier_perfect_and_worst`: `brier([1,0],[1,0]) == 0`; `brier([0,1],[1,0]) == 1`
  - `test_ece_perfectly_calibrated_is_zero`: p=[0.0]*5+[1.0]*5 with matching y gives 0
  - `test_combiner_prefers_direct_fresh_evidence`: strong features predict higher than weak features
  - `test_fit_changes_weights_and_roundtrips`: fit on a separable toy set, then save and load give the same predictions
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: logistic combiner, Brier, ECE, reliability plot`.

### Task 8: Conflict detection and resolution (R5)

**Files:**
- Create: `cse/conflicts.py`
- Test: `tests/test_conflicts.py`

**Interfaces:**
- Produces:
  - `find_conflicts(jev, query, evidence: list[Evidence], top_n: int, trace) -> list[tuple[str, str, float]]`: uses the top `top_n` by `p_support`, all pairs, **one** Jev call with a `choice` per pair (`pair_<i>_<j>`, criteria `{"agree":..., "contradict":..., "unrelated":...}`). Returns `(id_a, id_b, p_contradict)` for pairs whose choice is `contradict`. Logs a `conflict` event.
  - `resolve(conflict, by_id: dict[str, Evidence], margin: float) -> str | None`: returns the winning ID if the `p_support` gap ≥ margin, else `None` (unresolved)

- [ ] **Step 1: Write tests**
  - `test_find_conflicts_one_call_pairs`: 3 evidence items with `top_n=3` give 3 pair questions in 1 call
  - `test_resolve_clear_winner`: p_support 0.9 vs 0.4 with margin 0.15 picks the 0.9 one
  - `test_resolve_too_close_returns_none`: 0.6 vs 0.55 gives `None`
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: pairwise conflict detection and resolution`.

### Task 9: Engine pipeline (R1–R6)

**Files:**
- Create: `cse/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything from Tasks 2–8
- Produces: `Engine(connector: Connector, jev: Decider, llm, combiner: Combiner, settings: Settings, today: date | None = None, rank: bool = True, name: str = "engine")` with `.run(question: str, budget: int | None = None) -> tuple[Result, Trace]`. With `rank=False`, step 2 is replaced by fixed alphabetical round-robin and **no** `rank` decision is made (this is B1). Everything else is unchanged.

Control flow (from README §3 and §5):
1. If `check_ambiguity` ≥ `ambiguity_threshold`, return a `clarify` result whose answer is a clarifying question (the LLM is asked for one), with 0 calls used.
2. `rank_sources`; drop sources below `source_floor`. If none remain, keep the top 1.
3. Loop over the ranked sources while the budget remains: search `top_k`, `score_evidence` on the new records, recompute `mark_superseded` over all evidence, set `p_support = combiner.predict`, then run `find_conflicts` on the accepted evidence (`p_support ≥ accept_threshold`). Next, the sufficiency `noul` on the query plus accepted evidence (with any conflicts named in the state), asked in the **same** Jev call as the underspecification `noul` ("Does the evidence show the query could refer to different things?"). If P(underspecified) ≥ `ambiguity_threshold`, return `clarify`, naming the readings found. Log a `round` event `{source, new_ids, p_sufficient, decision}`. Stop when `p_sufficient ≥ sufficiency_threshold` **and** there are no unresolved conflicts.
4. Outcome:
   - Sufficient, with no conflicts or with resolved conflicts: the action is `answered`. Losing records are dropped and the LLM gets a note naming the outdated or contradicted record.
   - An unresolved conflict when the budget runs out: the action is `answered_with_conflict`, and the note tells the LLM to present both sides.
   - Not sufficient when the budget runs out, or no accepted evidence: the action is `withheld`. The answer lists what was found and what is missing, and the LLM is not called.
   - If the LLM returns zero valid citations, downgrade to `withheld`.
5. `explanation`: built from the `rank` event plus cited sources, e.g. `"Searched tickets (P=0.81), conversations (P=0.55); skipped docs (P=0.12). Answer based on T-482."`
6. Save the trace, then fill `calls_used`, `cost_usd` (Jev + LLM) and `trace_id`.

- [ ] **Step 1: Write tests** (FakeJev and FakeLLM with MockConnector)
  - `test_answers_with_citations_and_explanation`: an answerable mock question gives `action == "answered"`, citations ⊆ the question's `gold_evidence`, and `"P=" in explanation`
  - `test_stops_early_when_sufficient`: sufficiency 0.9 after round 1 gives `calls_used == 1` with budget 6
  - `test_retrieves_further_when_insufficient`: sufficiency 0.2 then 0.9 gives `calls_used == 2`
  - `test_withholds_when_no_evidence`: a connector returning `[]` gives `action == "withheld"` and the LLM is never called
  - `test_budget_one_single_call`: budget 1 gives `calls_used == 1`
  - `test_clarify_on_ambiguous`: ambiguity 0.9 gives `action == "clarify"` and `calls_used == 0`
  - `test_clarify_after_retrieval_when_underspecified`: ambiguity 0.1 and underspecified 0.9 give `action == "clarify"` and `calls_used ≥ 1`
  - `test_rank_false_round_robin_no_rank_event`: `rank=False` with budget 3 searches `conversations`, `docs`, `tickets` in that order, and the trace has no `rank` event
  - `test_rank_happens_before_retrieve`: in the trace, the `rank` event's `seq` is less than the first `retrieve` event's `seq` (C1)
  - `test_conflict_resolved_drops_loser`: the stale record is not in the citations, and the trace has a `conflict` event
  - `test_trace_has_all_stages`: event types include `ambiguity`, `rank`, `retrieve`, `score`, `round`, `answer`
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: engine pipeline with budgeted loop and decision outcomes`.

### Task 10: Baseline ladder B0 and B1 (R7, C1)

**Files:**
- Create: `cse/baseline.py`
- Test: `tests/test_baseline.py`

**Interfaces:**
- Produces:
  - `NaiveBaseline(connector, llm, settings).run(question, budget=None) -> tuple[Result, Trace]` (**B0**). It spreads the budget round-robin over `sources()` in fixed (alphabetical) order, searches `top_k` each time, never stops early, and does no scoring or checks. Every record goes to the LLM, and the action is always `answered` unless no records came back (then `withheld`). The trace `system` is `"B0"`.
  - `make_b1(connector, jev, llm, combiner, settings) -> Engine`: returns `Engine(..., rank=False, name="B1")`. This is the **required baseline**: identical to the engine except that query-aware source prioritization is removed.

- [ ] **Step 1: Write tests**
  - `test_b0_uses_full_budget_round_robin`: budget 6 over 3 sources gives 2 calls per source, `calls_used == 6`
  - `test_b0_never_clarifies`: an ambiguous question still gives `action != "clarify"`
  - `test_b1_differs_only_in_ranking`: B1 and the engine on the same question with the same FakeJev both run the `score` and `round` stages; only the engine has a `rank` event
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: baseline ladder (B0 naive, B1 required baseline)`.

### Task 10b: Heuristic decider (S8, Jev justification)

**Files:**
- Create: `cse/heuristic.py`
- Test: `tests/test_heuristic.py`

**Interfaces:**
- Consumes: the `Decider` protocol and question `meta` (Task 3)
- Produces: `HeuristicDecider()` implementing `Decider` with `cost_usd = 0.0`. It answers by question name prefix:
  - `src_*` (noul): token overlap between `meta.query` and `meta.source_desc`, scaled to [0, 1]
  - `ambiguous`/`underspecified` (noul): 0.8 if the query has ≤ 3 content tokens and contains a pronoun (`it`, `this`, `that`, `they`), else 0.1
  - `rel_*` (score): overlap of query tokens with `meta.text`, bucketed to levels 0–3
  - `dir_*` (score): `rel` level, +1 if the text contains a number, date, or a cue word (`because`, `caused`, `fixed`, `is`, `set to`), capped at 3
  - `pair_*` (choice): `contradict` if the two texts share a topic token and both contain different numbers, else `unrelated`
  - `sufficient` (noul): fraction of query content tokens covered by the accepted evidence

- [ ] **Step 1: Write tests**
  - `test_source_overlap_ranks_matching_source_higher`
  - `test_dir_number_bonus`: a text with a number scores one level higher than the same text without it
  - `test_pair_contradict_different_numbers`: `"timeout is 30s"` vs `"timeout is 10s"` gives `contradict`
  - `test_engine_runs_with_heuristic`: `Engine(..., jev=HeuristicDecider())` answers an answerable mock question
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: heuristic decider for Jev comparison`.

### Task 11: Evaluation and CLI (E1–E5, O1)

**Files:**
- Create: `cse/eval.py`, `cse/__main__.py`
- Test: `tests/test_eval.py`

**Interfaces:**
- Produces:
  - `evidence_pr(cited: list[str], gold: list[str]) -> tuple[float, float]` (precision, recall; an empty `cited` gives precision 1.0 when `gold` is also empty, else 0.0)
  - `action_correct(result, expected_action) -> bool` (`answered_with_conflict` counts as `answered`)
  - `answer_correct(result, expected_answer, judge) -> bool`: `judge` is a Jev `noul` ("Does the response state the same facts as the reference?") with threshold 0.5; `FakeJev` is used in tests
  - `evaluate(system, questions, budget) -> dict`: per-question rows plus aggregates `accuracy`, `evidence_precision`, `evidence_recall`, `abstain_precision`, `abstain_recall`, `avg_calls`, `accuracy_per_call`, `avg_cost`
  - `calibration_report(engine_rows) -> dict`: Brier score, ECE, and a reliability plot for **every** reported probability, read from the traces:
    - `p_useful` per source, labelled 1 if the source holds any gold evidence
    - `p_ambiguous`, labelled 1 if `expected_action == "clarify"` and the question is ambiguous before retrieval
    - `p_support` per evidence item, labelled 1 if the record is in the gold evidence
    - `p_sufficient` on the final round, labelled 1 if the answer is judged correct
    - `p_underspecified`, labelled 1 if `expected_action == "clarify"` after retrieval
    - Writes contradiction strength under a "Scores (no label)" heading, never as a probability
  - `main(argv)`: `python -m cse.eval --system engine|engine-heuristic|b1|b0|all --budget N --budget-unit calls|tokens|both [--data data/mock] [--fit]`. `all` runs B0, B1, engine-heuristic, and engine under the same budget. `--fit` fits the combiner on the questions with 5-fold cross-validation and saves it to `reports/combiner.json`. Writes `reports/results.md` (comparison table) and `reports/calibration.md`.
  - `python -m cse "question" --budget N` prints the `Result` JSON

- [ ] **Step 1: Write tests**
  - `test_evidence_pr`: cited `["A","B"]` against gold `["A"]` gives `(0.5, 1.0)`
  - `test_action_correct_conflict_counts_as_answered`
  - `test_evaluate_all_writes_report` (FakeJev/FakeLLM, mock data, `tmp_path` report dir): `results.md` has rows for `B0`, `B1`, `engine-heuristic`, and `engine`
  - `test_calibration_report_covers_every_probability`: `calibration.md` has sections for `p_useful`, `p_ambiguous`, `p_support`, `p_sufficient`, `p_underspecified`, and lists contradiction under "Scores (no label)"
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: evaluation harness, calibration report, CLI`.

### Task 12: MCP — engine server, source servers, client adapter (X4, S1–S3)

**Files:**
- Create: `cse/mcp_server.py`, `scripts/serve_sandbox_mcp.py`, `cse/connectors/mcp_client.py`
- Test: `tests/test_mcp.py`

**Interfaces:**
- Produces:
  - `cse/mcp_server.py`: `FastMCP("context-engine")` with tools `answer(question: str, budget: int | None = None) -> dict` (a `Result` dump), `get_trace(trace_id: str) -> dict`, and `list_sources() -> list[dict]`. Run with `python -m cse.mcp_server` (stdio).
  - `scripts/serve_sandbox_mcp.py --source NAME [--data DIR]`: `FastMCP(NAME)` whose instructions are the source description, with tool `search(query: str, k: int = 4) -> list[dict]` (Record dumps). The tool description is the source description plus the record types.
  - `MCPConnector(servers: dict[str, list[str]])` maps a source name to its server command argv. `.sources()` connects once per server, reads the `search` tool description into `Source(name, description)`, and caches it. `.search()` calls the `search` tool and parses the result into `Record`s. It runs a dedicated asyncio loop in a background thread so the sync pipeline can call it.

- [ ] **Step 1: Write tests**
  - `test_engine_server_lists_tools`: an in-process FastMCP `list_tools()` gives the names `{"answer","get_trace","list_sources"}`
  - `test_mcp_connector_roundtrip` (spawns `scripts/serve_sandbox_mcp.py --source tickets` over stdio): `sources()[0].name == "tickets"` and the description is non-empty. `search("login", 2)` returns at most 2 `Record`s with `source == "tickets"`.
  - `test_mcp_connector_respects_budget`: wrapped in `BudgetedConnector(limit=1)`, the second search raises `BudgetExceeded`
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `feat: MCP engine server, source servers, client adapter`.

### Task 13: Sandbox stub, live smoke run, README sync

**Files:**
- Create: `cse/connectors/sandbox.py`
- Modify: `README.md` (§11 layout and §12 commands, to match the real file names)
- Test: `tests/test_live.py`

**Interfaces:**
- Produces: `SandboxConnector(base_url: str, api_key: str | None)`, which implements `Connector`. Each method raises `NotImplementedError("map organizer API here")`, with a docstring listing the fields to map into `Source` and `Record`.

- [ ] **Step 1:** Write `test_live_engine_on_mock` (`@pytest.mark.live`): a real Jev and LLM run one answerable mock question, giving `action == "answered"` and `cost_usd < 0.01`.
- [ ] **Step 2:** Run `.venv/bin/pytest -v -m "not live"`; expect all PASS.
- [ ] **Step 3:** With a key, run `.venv/bin/pytest -m live -v` and `.venv/bin/python -m cse.eval --system all --budget 6 --fit`. Expected: `reports/results.md` exists with rows for all four systems; the engine beats B1 on evidence precision or accuracy per call.
- [ ] **Step 4:** Update the README layout and commands to match the code.
- [ ] **Step 5:** Commit `feat: sandbox connector stub, live smoke test, README sync`.

---

## Deferred (after skeleton, per owner)

- Review Hermes (`~/.hermes/hermes-agent/tools/registry.py`: self-registering tools with `check_fn`) and OpenHands (Action → Observation, event stream) for patterns to adopt in source registration and trace events.
- Optional extensions X1–X3 (adaptive Beta priors, feedback loop, Streamlit evidence-weight view).
- LLM function-calling agent as a second baseline.
