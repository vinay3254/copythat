# CopyThat

CopyThat is a query-aware context selection engine for AI agents. It decides **where to look** before retrieval, **what to trust** after retrieval, and **when to stop, ask, or abstain** — all within a fixed retrieval budget, with every decision logged for inspection.

Built for *Challenge 1: An Intelligent Context Selection Engine*.

Decision points are handled by [TypeSafe Jev](https://typesafe.ai/blog/introducing-system-one-models-and-jev) (`typesafe/jev-1.13` via OpenRouter), a structured decision model that returns typed, calibrated probabilities instead of free text. A general LLM is used only to write the final cited answer.

> **Status:** working product: engine, three datasets (mock, synthetic company DB, Apache Kafka in progress), Standard LLM baseline, web UI with live token counter, MCP server. 181 automated tests. Workflow diagram: [`docs/workflow.svg`](docs/workflow.svg).

## How CopyThat works

An AI agent asks a question. Instead of searching every source and trusting whatever comes back, CopyThat decides **where to look**, **what to trust**, and **whether it knows enough**, then answers with citations.

```
Question
  1. Is it clear?           too vague ("Is it fixed?")       -> ask a clarifying question, 0 searches
  2. Where to look?         rank sources by P(useful)         docs 0.61 · tickets 0.56 · people 0.08 (skipped)
  3. Search, best first     within a fixed budget (e.g. 6 calls); confirm with a second source before stopping
  4. What to trust?         score each record: relevance, directness (Jev) · authority, freshness (rules)
                            newer, comparably authoritative records supersede older ones
                            contradictions settled by credibility = authority x freshness
  5. Enough to answer?      sufficient -> answer · two meanings -> clarify · nothing -> withhold
  6. Answer                 an LLM writes only from accepted evidence; invented citations are dropped
Every step is logged in a trace (id, parent, timestamp) that the UI and judges can inspect.
```

**Who decides what**

| Part | Technology | Role |
|---|---|---|
| Decisions (steps 1, 2, 4, 5) | TypeSafe Jev via OpenRouter: typed, calibrated probabilities | where to look, relevance, conflicts, sufficiency |
| Retrieval | SQLite FTS5 (BM25) | fast keyword search per source |
| Trust rules | authority by source and author role, freshness decay, supersession | which record wins a conflict |
| Answer writing | any OpenAI-compatible LLM (local OmniRoute in our setup) | the final cited sentence |
| Fallbacks | 10 rotating OpenRouter keys, then a rule-based decider | the demo never stops |

**Ways to use it**
- **Web UI** (`python -m cse.web`, http://127.0.0.1:8600): switch between **Standard LLM**, **CopyThat** and **Compare**; live token and cost counter; details panel with source bars, evidence cards, rounds, SQL queries and the full trace.
- **MCP server** (`python -m cse.mcp_server`): tools `answer`, `compare`, `get_trace`, `list_sources`, so any agent (Claude Code, Cursor) can use CopyThat.
- **CLI** (`python -m cse "question"`) and **evaluation** (`python -m cse.eval`).

## What we built and achieved

**Built**
- The engine (source ranking, budgeted retrieval, four-factor evidence scoring, calibrated combiner, conflict resolution, clarify and withhold paths) with a full decision trace.
- A fair opponent: a **Standard LLM** that writes its own read-only SQL over the same database, with the same answer model and budget.
- Baseline ladder: B0 (search everything), B1 (CopyThat without source ranking), rule-based CopyThat, full CopyThat.
- Datasets: a 42-record mock set, a **16,000-record synthetic company database** with planted traps (duplicate names, outdated docs, wrong chat guesses, renamed projects, role changes), and **real Apache Kafka data** (12,200 JIRA tickets, docs across versions, KIPs, mailing lists; build in progress).
- Web UI (React, Tailwind, liquid-glass splash), MCP server, Streamlit analysis view, 181 tests, calibration reports.

**Measured results** (all live runs, real decision model)

| Test | Result |
|---|---|
| 20-question mock set | CopyThat **0.95** accuracy vs **0.90** for B1 and **0.75** for search-everything, with fewer retrievals (2.4 vs 3.0 vs 6.0) |
| Same engine with rules instead of Jev | **0.35**: the decision model is what makes it work |
| 30-question company database (latest run) | CopyThat and the Standard LLM both **63%** accurate; CopyThat about **3x cheaper** per question ($0.0006 vs $0.0019) and faster on average (6.2 s vs 9.5 s) |
| Not-in-the-data questions | both refuse, but CopyThat answers in about 4 s vs 11-37 s and costs 4-10x less |
| Duplicate names ("What did Priya work on?") | CopyThat asks which Priya; the Standard LLM merged two different people into one answer |

**Honest limits**
- On plain lookups and counting questions, the Standard LLM ties or wins; CopyThat's edge is trust (outdated, conflicting, ambiguous, missing information), cost and explainability.
- Some test questions were written by us; the real Kafka set and the organizers' data are the stronger tests.
- Average latency is about 6 s; work to reach 2-3 s is in progress.

![Workflow](docs/workflow.png)

---

## Table of contents

1. [Requirement coverage](#1-requirement-coverage)
2. [Architecture](#2-architecture)
3. [Workflow, step by step](#3-workflow-step-by-step)
4. [Evidence scoring and calibration](#4-evidence-scoring-and-calibration)
5. [Handling conflicts, gaps, and ambiguity](#5-handling-conflicts-gaps-and-ambiguity)
6. [Baseline and evaluation](#6-baseline-and-evaluation)
7. [Retrieval trace log](#7-retrieval-trace-log)
8. [Optional extensions](#8-optional-extensions)
9. [MCP integration](#9-mcp-integration)
10. [Jev API reference](#10-jev-api-reference)
11. [Project layout](#11-project-layout)
12. [Setup and usage](#12-setup-and-usage)
13. [Build timeline (24 h)](#13-build-timeline-24-h)

---

## 1. Requirement coverage

Every requirement from the challenge brief (`G1.pdf`, Challenge 1), mapped to where it is handled. The audit was redone line by line against the brief; rows marked † were added or changed in that audit.

### Problem and challenge statement

| # | Brief says | How it is met |
|---|---|---|
| P1 | The agent must decide **where to look** | Query-aware source ranking before any retrieval ([3.3](#33-rank-sources-before-retrieval)) |
| P2 | …**which evidence deserves greater weight** | Evidence scoring and calibrated `p_support` ([4](#4-evidence-scoring-and-calibration)) |
| P3 | …and **when the available context is insufficient** | Sufficiency check, clarify and withhold paths ([5](#5-handling-conflicts-gaps-and-ambiguity)) |
| P4 † | Retrieving from every source raises **cost**, adds **irrelevant** information, and produces **conflicting** answers | Cost: budget plus early stop, with cost in USD per question reported. Irrelevant: source floor plus relevance score. Conflicting: conflict check. |
| C1 † | Demonstrate **both** source selection **before** retrieval **and** evidence assessment **after** retrieval | Two separate trace stages, `rank` (before any `retrieve`) and `score`/`conflict`/`round` (after). The evaluation reports each stage's effect separately through the baseline ladder ([6.1](#61-baseline-ladder)). |

### Core requirements

| # | Requirement (from brief) | How it is met | Section |
|---|---|---|---|
| R1 | Work with at least three distinct context sources | Connector layer wraps the organizer sandbox: **documents**, **conversations**, **tickets** (plus any extra sources provided). Each source is registered with a name, description, record types, and date range. | [3.1](#31-load-sources) |
| R2 | Rank sources using the user's question and available source descriptions or metadata | Jev `noul` question per source, with the query **and** the source's description/metadata in `state`. Output: P(source useful). All sources ranked in a single call. | [3.3](#33-rank-sources-before-retrieval) |
| R3 | Retrieve relevant information within a fixed retrieval budget | Every connector call goes through a `BudgetedConnector` that counts calls (and tokens if the budget is token-based) and hard-stops at the organizer budget. Sources are retrieved in rank order. | [3.4](#34-budgeted-retrieval-loop) |
| R4 | Score evidence using relevance, authority, freshness, and directness | Relevance and directness: Jev ordinal `score`. Authority: source-type and author-role table. Freshness: date decay plus a supersession check. The four features combine into one calibrated probability. | [4](#4-evidence-scoring-and-calibration) |
| R5 † | Handle contradictory or insufficient evidence by retrieving further, requesting clarification, or withholding an unsupported conclusion | Explicit conflict check (Jev `choice`: agree / contradict / unrelated) on the top evidence; a sufficiency check (Jev `noul`); an ambiguity check before retrieval **and** an underspecification check after retrieval (evidence supports several readings of the query). All three allowed actions are used. | [5](#5-handling-conflicts-gaps-and-ambiguity) |
| R6 | Return an answer with citations and a concise explanation of source selection | LLM writes the answer using only the accepted evidence; each claim cites an evidence ID. A 1–3 line "why these sources" note is generated from the trace (source probabilities and scores). | [3.8](#38-answer) |
| R7 † | Compare performance against a baseline that retrieves without query-aware source prioritization | **Baseline ladder.** B1 (the required baseline) is identical to the engine **except** that sources are visited uniformly, without query-aware ranking. Its evidence checks are the same, so the comparison isolates source prioritization. B0 (naive: no ranking, no checks) shows what the evidence checks add. All systems use the same budget and the same answer LLM. | [6.1](#61-baseline-ladder) |

### Scope and organizer-provided inputs

| # | Item | How it is handled |
|---|---|---|
| S1 | Sandbox of documents, conversations, and tickets | Loaded through `connectors/`; a mock implementation with the same interface lets the pipeline run before the sandbox arrives. |
| S2 | Common connector interface or mock APIs | `connectors/base.py` defines one interface; an adapter maps it to the organizer API. Swapping data needs no pipeline change. |
| S3 | Production platform integrations not required | None are built. Sources can be reached over **MCP**, matching the brief's framing ("documents, repositories, conversations, and tickets through MCP or similar integrations"); see [9](#9-mcp-integration). |
| S4 | Dataset contains relevant, irrelevant, **outdated**, and **conflicting** information | Irrelevant: filtered by source ranking and relevance score. Outdated: freshness decay plus supersession. Conflicting: explicit conflict check. |
| S5 † | Organizers define retrieval budgets | The budget **value and unit** come from config or the CLI (`--budget N --budget-unit calls\|tokens\|both`), never hard-coded. **Assumption until organizers confirm:** the unit is retrieval calls (`search`); discovery calls are not counted. See [Assumptions](#assumptions). |
| S6 | Practice questions with supporting evidence | Used to (a) tune Jev instructions, (b) fit the calibration model, and (c) measure evidence precision and recall against the gold evidence. |
| S7 † | Probabilistic models allowed; probabilities **must be evaluated for calibration** | **Every** value reported as a probability has a ground-truth label and is evaluated (Brier score, ECE, reliability diagram): source usefulness, ambiguity, evidence support, and sufficiency. A value with no available label (e.g. contradiction strength on real data) is reported as a **score**, never a probability. Table in [4.1](#41-calibration-every-reported-probability). |
| S8 † | "Probabilistic models **or other justified scoring methods**" | Jev is a choice, not a requirement, and it is justified with measurements: the same pipeline runs with a **heuristic decision layer** (BM25 and keyword rules, no model) in place of Jev, so the gain from Jev is measured, not claimed. The decision layer sits behind one interface, so either can be used. See [6.3](#63-why-jev-justification). |

### Evaluation criteria

| # | Judged on | What we report |
|---|---|---|
| E1 | Evidence selection | Precision and recall of cited evidence against the gold supporting evidence |
| E2 | Answer correctness | Accuracy (exact or judged match) on the practice and hidden questions |
| E3 | Appropriate handling of insufficient context | Abstain and clarify precision and recall (did we abstain when we should, and only then?) |
| E4 | Retrieval efficiency under the same budget | Calls and tokens used per question, accuracy per call, and cost in USD, for every system under the **same** budget |
| E5 | Judges inspect retrieval logs and final answers | One JSON trace per question with every decision, probability, and reason ([7](#7-retrieval-trace-log)) |

### Expected outcome

| # | Outcome | Evidence |
|---|---|---|
| O1 | Selects useful context more effectively than the baseline | Results table in `reports/results.md` comparing B0, B1, the heuristic engine, and the engine on E1–E4 |
| O2 | Makes its decisions inspectable | Trace logs, plus the optional evidence-weight view |

### Optional extensions (stretch)

| # | Extension | Plan |
|---|---|---|
| X1 | Adaptive source selection | Per (query-type, source) Beta priors updated from outcomes and blended with Jev's P(useful) — [8.1](#81-adaptive-source-selection) |
| X2 | Feedback-based improvement | Thumbs up/down or gold labels update the priors and refit the calibrator — [8.2](#82-feedback-based-improvement) |
| X3 | Visualization of changing evidence weights | Streamlit view of source probabilities and evidence scores per retrieval round — [8.3](#83-evidence-weight-visualization) |
| X4 | Agent integration over MCP (our addition) | Engine exposed as an MCP server so any MCP agent can call it; sources reachable through an MCP client adapter — [9](#9-mcp-integration) |

### Assumptions

Assumptions made where the brief is silent. Each is configurable and will be checked against the organizer materials on the day.

| Assumption | Default | Switch |
|---|---|---|
| Budget unit | Retrieval calls; discovery not counted | `--budget-unit tokens\|both` |
| Answer correctness | Judged match against the practice answer | Exact match if organizers give short answers |
| Source set | The three sandbox sources; extra sources register automatically | none needed |

---

## 2. Architecture

```mermaid
flowchart TD
    Q[User question] --> A{Ambiguity check<br/>Jev noul}
    A -- ambiguous --> CLAR[Return clarifying question]
    A -- clear --> R[Source ranking<br/>Jev noul per source<br/>query + source metadata]
    R --> L[Budgeted retrieval loop<br/>best source first]
    L --> S[Evidence scoring<br/>relevance, directness: Jev score<br/>authority: table<br/>freshness: decay + supersession]
    S --> C[Calibrated combiner<br/>logistic regression]
    C --> K{Conflict check<br/>Jev choice on top-k pairs}
    K --> SUF{Sufficiency check<br/>Jev noul}
    SUF -- insufficient, budget left --> L
    SUF -- insufficient, budget spent --> ABS[Withhold: report what is known and what is missing]
    SUF -- unresolved conflict --> CONF[Answer with both sides + uncertainty]
    SUF -- sufficient --> ANS[LLM answer with citations<br/>+ source-selection explanation]
    L -. every decision .-> T[(Trace log JSON)]
    S -.-> T
    K -.-> T
    SUF -.-> T
```

**Design rule:** Jev makes every **decision** (route, score, compare, stop). The LLM only **writes** the final answer. This keeps decisions fast, cheap, typed, and calibrated, and keeps the trace readable.

---

## 3. Workflow, step by step

### 3.1 Load sources

Each source is registered with metadata used later for ranking:

```python
Source(
    name="tickets",
    description="Jira-style bug reports, incidents, and feature requests with status and assignee",
    record_types=["bug", "incident", "feature_request"],
    date_range=("2025-01-01", "2026-10-30"),
    authority_prior=0.8,
)
```

### 3.2 Ambiguity check

One Jev `noul` call: *"Is this query too ambiguous to answer without clarification?"* If P > threshold (tuned on the practice set), return a clarifying question and stop. This spends no retrieval budget.

### 3.3 Rank sources (before retrieval)

A single Jev call holds one `noul` question per source. `state` contains the query plus every source's description and metadata. The output is P(useful) per source, sorted. Sources below a floor are skipped entirely.

### 3.4 Budgeted retrieval loop

```
while budget remains:
    pick the highest-ranked source not yet exhausted
    retrieve top-k chunks (BM25 inside the source)
    score new evidence (section 4)
    run the conflict check on the current top evidence (section 5)
    run the sufficiency check
    if sufficient: break
```

Cheap, high-probability sources go first, and the loop stops **early** once evidence is sufficient. Unused budget is reported as an efficiency gain.

### 3.5 Score evidence

See [section 4](#4-evidence-scoring-and-calibration).

### 3.6 Conflict check

See [section 5](#5-handling-conflicts-gaps-and-ambiguity).

### 3.7 Sufficiency check

Jev `noul`: *"Does the accepted evidence fully and consistently answer the query?"* The state holds the query plus the top evidence with scores.

### 3.8 Answer

The LLM is prompted with **only** the accepted evidence and must cite evidence IDs for each claim. The source-selection explanation is built from the trace, not invented by the LLM:

> Searched **tickets** (P=0.81) and **conversations** (P=0.55); skipped **docs** (P=0.12, docs do not cover live incidents). Answer based on ticket #482 (newest, highest authority).

---

## 4. Evidence scoring and calibration

| Factor | Method | Output |
|---|---|---|
| **Relevance** | Jev `score`, ordinal levels `[off-topic, mentions topic, related, highly relevant]` | Expected level 0–3 plus a probability per level |
| **Directness** | Jev `score`, levels `[no answer, mentions topic, partial answer, direct answer]` | Expected level 0–3 plus a probability per level |
| **Authority** | Lookup: source-type prior × author-role weight (e.g. official doc > lead engineer ticket > casual chat) | 0–1 |
| **Freshness** | Exponential decay by age, plus a **supersession** penalty when a newer record on the same topic exists | 0–1 |

**Combiner:** a logistic regression over the four features predicts *P(evidence is gold supporting evidence)*. It is fit on the practice questions' gold evidence, so its output is a **probability** and is evaluated for calibration.

### 4.1 Calibration: every reported probability

The brief requires that "scores described as probabilities must be evaluated for calibration". Every probability the engine reports has a label from the practice questions:

| Probability | Ground-truth label | Label comes from |
|---|---|---|
| P(source useful) | Source contains at least one gold evidence record | Practice questions' supporting evidence |
| P(ambiguous) | Expected action is `clarify` | Practice questions |
| P(evidence supports) (`p_support`) | Record is in the gold evidence | Practice questions' supporting evidence |
| P(sufficient) | Final answer judged correct | Evaluation run |
| P(underspecified) | Expected action is `clarify` after retrieval | Practice questions |
| Contradiction strength | No label in organizer data | Reported as a **score** |

`reports/calibration.md` holds Brier score, ECE, and a reliability diagram for each row with a label. The combiner is fit with 5-fold cross-validation, so its calibration is never reported on the data it was fit on. If organizer data lacks a label for a row, that value is relabelled a score in the output.

---

## 5. Handling conflicts, gaps, and ambiguity

The brief allows three responses: **retrieve further**, **request clarification**, or **withhold an unsupported conclusion**. Each situation maps to one of them:

| Situation | Detected by | Action |
|---|---|---|
| Query is ambiguous | Ambiguity check (3.2) | **Request clarification** |
| Evidence insufficient, budget left | Sufficiency check | **Retrieve further** from the next-ranked source |
| Evidence points to several readings of the query (e.g. two products named "Atlas") | Underspecification check (Jev `noul`, run with the sufficiency check) | **Request clarification**, naming the readings found |
| Evidence insufficient, budget spent | Sufficiency check | **Withhold**: state what was found and what is missing |
| Contradiction, one side clearly stronger | Conflict check plus combined score (fresher and more authoritative wins by margin > δ) | Answer with the stronger side; mention the outdated or contradicting record |
| Contradiction, sides comparable | Conflict check, score gap < δ | **Retrieve further** if budget allows, else **withhold** a single conclusion and present both sides with uncertainty |

**Conflict check:** Jev `choice` with options `agree / contradict / unrelated` on pairs from the top 3–5 evidence items only (at most 10 pairs), which keeps cost bounded.

---

## 6. Baseline and evaluation

### 6.1 Baseline ladder

All systems share the connector, the **same budget**, the same BM25 search, and the same answer LLM. Each step changes one thing, so every gain can be attributed.

| System | Source ranking | Evidence checks (scoring, conflict, sufficiency, clarify/withhold) | Decision layer |
|---|---|---|---|
| **B0 naive** | none: round-robin in fixed order | none; all chunks go to the LLM | none |
| **B1 required baseline** | **none: round-robin in fixed order** | **same as engine** | Jev |
| **Engine (heuristic)** | query-aware | same as engine | heuristic rules |
| **Engine** | query-aware | full | Jev |

- **Engine vs B1** answers the brief's question: what does query-aware source prioritization add? This is the only difference between the two systems.
- **B1 vs B0** shows what evidence assessment after retrieval adds.
- **Engine vs Engine (heuristic)** justifies the Jev choice ([6.3](#63-why-jev-justification)).

### 6.2 Metrics

| Metric | Measures |
|---|---|
| Answer accuracy | Correctness (E2) |
| Evidence precision and recall vs gold | Evidence selection (E1) |
| Abstain/clarify precision and recall | Insufficient-context handling (E3) |
| Calls and tokens per question, accuracy per call | Efficiency (E4) |
| Brier score and ECE | Calibration (S7) |

`python -m cse.eval --system all` runs the practice questions through every system and writes `reports/results.md`.

### 6.3 Why Jev (justification)

The brief allows "probabilistic models or other justified scoring methods". Jev is used because:

1. **Calibration is required.** Jev is trained for calibrated decisions, which matches the requirement directly. We still measure it ([4.1](#41-calibration-every-reported-probability)) rather than trust the vendor.
2. **Typed output.** Every decision returns a valid typed value, so the pipeline has no parsing failures.
3. **Cost and latency.** About 300–450 input tokens per decision (≈ $0.00001) and under 500 ms, so several checks per question stay cheap.
4. **Measured, not assumed.** The heuristic engine replaces Jev with rules (BM25 overlap for relevance, keyword cues for directness, term-match coverage for sufficiency). If Jev does not beat it, the results say so.
5. **Replaceable.** Jev sits behind a `Decider` interface; the heuristic and Jev both implement it.

---

## 7. Retrieval trace log

One JSON file per question in `traces/`. Judges can read every decision.

```json
{
  "question": "Why is login slow?",
  "budget": {"limit": 6, "used": 3},
  "ambiguity": {"p_ambiguous": 0.08, "action": "proceed"},
  "source_ranking": [
    {"source": "tickets", "p_useful": 0.81},
    {"source": "conversations", "p_useful": 0.55},
    {"source": "docs", "p_useful": 0.12, "skipped": true}
  ],
  "rounds": [
    {
      "round": 1,
      "source": "tickets",
      "retrieved": ["T-482", "T-391"],
      "scores": {
        "T-482": {"relevance": 2.9, "directness": 3.0, "authority": 0.85, "freshness": 0.97, "p_support": 0.91},
        "T-391": {"relevance": 1.2, "directness": 0.4, "authority": 0.85, "freshness": 0.30, "p_support": 0.14}
      },
      "conflicts": [],
      "p_sufficient": 0.88,
      "decision": "stop: sufficient"
    }
  ],
  "answer": {"text": "...", "citations": ["T-482"]},
  "selection_explanation": "Searched tickets (P=0.81)...",
  "cost_usd": 0.00009
}
```

---

## 8. Optional extensions

### 8.1 Adaptive source selection
Keep a Beta(α, β) prior per (query type, source), updated when that source supplied gold evidence. Final source score = blend of Jev P(useful) and the prior mean. Over time, the engine learns which sources pay off for which question types.

### 8.2 Feedback-based improvement
User feedback (or gold labels) updates the Beta priors and is appended to the calibration set; the combiner is refit periodically.

### 8.3 Evidence-weight visualization
Streamlit page: source probability bars, then per-round evidence scores, showing how weights change as new evidence arrives and older evidence is superseded.

### 8.4 Status of the extensions
All three are built (`cse/adaptive.py`, UI toggle and 👍/👎 buttons, weight-change chart). On the 20-question mock set the adaptive engine scores 0.90 against the plain engine's 0.95: the questions are spread evenly across sources, so the learned priors (≈0.4 for every source) carry no signal and dilute Jev's ranking. Adaptive ranking is expected to help only when some sources consistently answer some kinds of question, so it is **off by default**.

---

## 9. MCP integration

The brief frames the problem around agents that reach sources "through MCP or similar integrations". The engine supports MCP on both sides.

```mermaid
flowchart LR
    AG[Any MCP agent<br/>Claude Desktop / Claude Code / Cursor] -- "tool: answer()" --> SRV[Engine MCP server]
    SRV --> P[Pipeline]
    P --> CON[Connector interface]
    CON --> MOCK[Mock / sandbox adapter]
    CON --> MCPC[MCP client adapter]
    MCPC -- list_tools / call_tool --> S1[Docs MCP server]
    MCPC --> S2[Conversations MCP server]
    MCPC --> S3[Tickets MCP server]
```

### 9.1 Input side: sources over MCP (client adapter)

- `connectors/mcp_client.py` implements the same connector interface as the mock and sandbox adapters, so the pipeline does not change.
- **Source metadata for ranking (R2)** comes from MCP discovery: server name, `list_tools` tool descriptions and input schemas, and `list_resources` descriptions. These go into Jev's `state` for the source-ranking call.
- **Budget (R3):** every `call_tool` / `read_resource` passes through the `BudgetedConnector`, so MCP calls count against the same budget. Discovery calls (`list_tools`) are cached once per session and are not counted as retrieval.
- **Trace (E5):** each MCP call is logged with server, tool, arguments, and returned record IDs.
- If the organizers' interface is not MCP, `scripts/serve_sandbox_mcp.py` wraps the sandbox as three small MCP servers (`mcp` 2.x `MCPServer`) (docs, conversations, tickets), so the MCP path can still be demonstrated.

### 9.2 Output side: the engine as an MCP server

`cse/mcp_server.py` (`mcp` 2.x `MCPServer`, all tools marked read-only) exposes:

| Tool | Input | Output |
|---|---|---|
| `answer` | `question: str`, `budget: int` (optional) | answer text, citations, source-selection explanation, action taken (answered / clarify / withheld), trace ID |
| `get_trace` | `trace_id: str` | full JSON trace for inspection |
| `list_sources` | none | registered sources with metadata and current priors |

Any MCP agent can then delegate "where to look and what to trust" to the engine. Demo: ask Claude a question in Claude Desktop or Claude Code, watch it call `answer`, then open the trace.

Register with Claude Code:

```bash
claude mcp add context-engine -- python -m cse.mcp_server
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "context-engine": {
      "command": "python",
      "args": ["-m", "cse.mcp_server"],
      "env": {"OPENROUTER_API_KEY": "..."}
    }
  }
}
```

---

## 10. Jev API reference

Jev is **not** available on `/chat/completions`. Use the decisions endpoint:

```
POST https://openrouter.ai/api/alpha/decisions
Authorization: Bearer $OPENROUTER_API_KEY
```

The request has `model`, `state` (string, object, or array), and `questions` (named map). Several questions can share one call.

| Type | Required fields | Response |
|---|---|---|
| `noul` | `instructions` | `{"noul": 0.81}`: probability the condition holds |
| `choice` | `instructions`, `criteria` (object: option → description) | `{"choice": "contradict", "probabilities": {...}, "confidence": 1}` |
| `score` | `instructions`, `criteria` (ordered array of levels) | `{"score": 2.59, "legend": {...}, "probabilities": {...}, "confidence": 0.59}`: expected level |

Example:

```json
{
  "model": "typesafe/jev-1.13",
  "state": "Claim A (ticket, 2026-10-01): timeout is 30s. Claim B (doc, 2025-03-01): timeout is 10s.",
  "questions": {
    "rel": {
      "type": "choice",
      "instructions": "How do claims A and B relate?",
      "criteria": {"agree": "same fact", "contradict": "incompatible facts", "unrelated": "different topics"}
    }
  }
}
```

Cost: about 300–450 input tokens per call, roughly $0.00001–0.00002. Output is free.

---

## 11. Project layout

```
context-selection-engine/
├── cse/
│   ├── connectors/      # base interface, sandbox adapter, mock, mcp_client, budget wrapper
│   ├── jev.py           # Decider interface; Jev client (noul/choice/score), retries
│   ├── heuristic.py     # rule-based Decider for the Jev comparison
│   ├── llm.py           # answer generation via OpenRouter chat
│   ├── ranking.py       # ambiguity + source ranking
│   ├── scoring.py       # relevance, directness, authority, freshness
│   ├── calibrate.py     # logistic combiner, Brier/ECE, reliability plot
│   ├── conflicts.py     # pairwise conflict check + resolution
│   ├── pipeline.py      # main loop: rank → retrieve → score → check → answer
│   ├── baseline.py      # B0 naive and B1 required baseline
│   ├── trace.py         # JSON trace writer
│   ├── eval.py          # metrics, results table
│   └── mcp_server.py    # engine exposed as an MCP server
├── scripts/
│   └── serve_sandbox_mcp.py  # wraps sandbox sources as MCP servers
├── app.py               # Streamlit view (optional)
├── traces/              # per-question trace logs
├── reports/             # results.md, calibration.md, plots
├── tests/
├── .env.example
└── README.md
```

---

## 12. Setup and usage

```bash
git clone https://github.com/vinay3254/copythat.git
cd context-selection-engine
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# OPENROUTER_API_KEY  -> Jev decisions (needs OpenRouter credit)
# LLM_BASE_URL, LLM_API_KEY, ANSWER_MODEL -> answer writer; any OpenAI-compatible
#   endpoint (OpenRouter if unset, or a local OmniRoute, e.g. http://127.0.0.1:20128)
# .env overrides shell variables
```

```bash
# answer one question
python -m cse.pipeline "Why is login slow?" --budget 6

# run evaluation: engine vs baseline
python -m cse.eval --system all --budget 6

# If LLM_BASE_URL uses the local OmniRoute endpoint, start that service first:
# OMNIROUTE_SERVER_HOST=127.0.0.1 omniroute serve --no-open --no-tray --headless

# web UI: clean chat with citation chips, a decisions panel
# (source ranking, evidence scores, rounds, baseline comparison, trace), 👍/👎 feedback
python -m cse.web            # http://127.0.0.1:8600 (serves the prebuilt web/)

# changing the UI: React + TypeScript + Tailwind 4 + shadcn layout in frontend/
cd frontend && npm install && npm run dev    # dev server, proxies /api to :8600
npm run build                                # rebuilds web/

# alternative analysis UI
streamlit run app.py

# run the engine as an MCP server
python -m cse.mcp_server
```

**Never commit `.env`.** It is listed in `.gitignore`.

**If Jev is unavailable** (no credit, bad key, outage), the engine switches to the rule-based decider automatically, logs a `decider_switch` event, and the results table reports how many decisions fell back.

---

## 13. Build timeline (24 h)

| Hours | Work |
|---|---|
| 0–1 | Read sandbox and practice questions; configure keys |
| 1–3 | Connector adapter, budget wrapper, BM25 |
| 3–7 | Pipeline end-to-end on one question |
| 7–9 | Conflict check, ambiguity check, abstain path |
| 9–11 | Baseline and eval script |
| 11–15 | Sleep |
| 15–17 | Tune Jev instructions; fit and evaluate the calibrator |
| 17–19 | Full run, results table, trace review |
| 19–20 | MCP server for the engine; MCP client adapter if organizers use MCP |
| 20–21 | Streamlit view (optional extensions) |
| 21–24 | Buffer, demo script, slides |

Everything that does not depend on organizer data (Jev client, budget wrapper, trace writer, metrics, mock connector, MCP server and MCP client adapter) is built **before** the event.

## Company database and SQL comparison

The shipped `data/company.db` is a deterministic SQLite fixture with 500 people,
80 projects, 6,000 tickets, 1,500 documents and 8,000 messages. The 30 practice
questions and planted-trap IDs are in `data/company/`. Regenerate them with
`python scripts/gen_company.py`; generation uses only the standard library.

The CLI, web server and MCP server select the company dataset when its database
exists. Set `CSE_DATASET=mock` to use the original fixture, or `CSE_DATASET=company`
to select the database explicitly. Evaluation also accepts `--data data/company`
or `--data data/mock`.

The header switches between Standard LLM, Context Engine and Compare. Standard
LLM uses a bounded, read-only text-to-SQL loop; the details panel shows its queries,
returned rows, errors and timing. Compare runs both systems concurrently under
the same retrieval-call budget. One final answer turn may follow the last SQL
query without spending another retrieval call. SQL output is capped at 50 rows
and 1,000 characters per text cell, with a two-second execution deadline.

Gold markers use exact question text, expected action and exact citation-set
agreement; they are not a semantic judgment of the generated prose. Loading
stages are an indicative animation; the elapsed timers measure the live request.

```bash
.venv/bin/pytest -q
.venv/bin/python -m cse.eval --data data/company --system engine llm-sql B1 --budget 6
cd frontend
npm ci
npm run build
# Browser checks start the Python server automatically and use the real APIs.
npx playwright install chromium
npm run test:e2e
```

For an existing browser/server installation, set `CSE_CHROMIUM_PATH` to the browser
executable and `CSE_BROWSER_URL` to the server URL. Browser checks require working
answer/decision services; unit tests use fake clients. The built UI uses local
assets and needs no CDN. Answer generation still requires the configured APIs.
Evaluation stops without writing new metrics on service or judge failure.

## MCP sources

Open **Sources** beside Upload, choose **Add source**, then choose a preset or
**Custom MCP server**. Save, **Test** with a sample query, inspect the preview,
and enable the server. Every dataset shares the same registry. Dataset sources
and uploaded files remain available alongside enabled MCP servers. The Context
Engine searches these sources under its usual retrieval budget. Standard SQL
mode still queries the dataset database; it does not search MCP tools.

Configuration is stored in the gitignored root `mcp_sources.json`; start from
`mcp_sources.example.json` if configuring by hand. The example presets are
initially disabled. In a clean checkout:

```bash
cp mcp_sources.example.json mcp_sources.json
# Put credential VALUES in .env or export them; never put them in registry JSON.
# Start the application normally, then test and enable the selected sources.
.venv/bin/python -m cse.web
```

For GitHub set `GITHUB_PERSONAL_ACCESS_TOKEN`. The official
[GitHub MCP server](https://github.com/github/github-mcp-server/blob/main/README.md)
runs with Docker using `ghcr.io/github/github-mcp-server` and read-only mode.
Separate presets select `search_issues`, `search_pull_requests` and `search_code`.
Docker must be installed and running.

For Slack set `SLACK_MCP_XOXP_TOKEN` to a user OAuth token. The maintained
[korotovsky Slack server](https://github.com/korotovsky/slack-mcp-server/blob/master/README.md)
uses `npx -y slack-mcp-server@latest --transport stdio` and
`conversations_search_messages` (`search_query`). Its README links the
[installation configuration](https://github.com/korotovsky/slack-mcp-server/blob/master/docs/03-configuration-and-usage.md).
Alternatively replace its environment map with references to both
`SLACK_MCP_XOXC_TOKEN` and `SLACK_MCP_XOXD_TOKEN` for browser authentication.
A bot token cannot search messages. Missing variables appear as **needs token**;
the application only exposes variable names and whether each is set.

The filesystem preset needs `MCP_FILESYSTEM_ROOT` set to an absolute folder path;
the git preset needs `MCP_GIT_REPO` set to an absolute repository path. You can
also replace their path placeholders in the argument list and `extra_args` with
literal local paths. Filesystem retrieval calls `directory_tree` and
`read_text_file`, then ranks file contents with BM25. It does not use the
filename-only `search_files` tool. Git uses `git_log`; to read a revision, set
`search_tool` to `git_show`, `query_arg` to `revision`, and retain
`extra_args.repo_path`. Ask with a revision such as `HEAD:README.md`.

Other shipped, upstream-documented packages:

| Preset | Package | Configuration |
| --- | --- | --- |
| Filesystem | [`@modelcontextprotocol/server-filesystem`](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md) | Folder path; no token |
| Git | [`mcp-server-git`](https://github.com/modelcontextprotocol/servers/blob/main/src/git/README.md) via `uvx` | Repository path; no token |
| Fetch / web | [`mcp-server-fetch`](https://github.com/modelcontextprotocol/servers/blob/main/src/fetch/README.md) via `uvx` | `fetch` takes a URL query, not keywords |
| Notion | [`@suekou/mcp-notion-server`](https://github.com/suekou/mcp-notion-server/blob/main/README.md) | `NOTION_API_TOKEN`; search tool discovered at connection time |
| Linear | [`linear-mcp-server`](https://github.com/jerhadf/linear-mcp-server/blob/main/README.md) | `LINEAR_API_KEY`; `linear_search_issues`. Upstream is deprecated. |
| Atlassian | [`mcp-atlassian`](https://github.com/sooperset/mcp-atlassian/blob/main/README.md) via `uvx` | Jira/Confluence URL, username and API token variables; search tool discovered |
| Google Drive | [`@isaacphi/mcp-gdrive`](https://github.com/isaacphi/mcp-gdrive/blob/main/README.md) | `CLIENT_ID`, `CLIENT_SECRET`, `GDRIVE_CREDS_DIR`; prior interactive OAuth setup required. `gdrive_search` returns file metadata. |

Custom stdio example (arguments are a JSON list, never a shell command):

```json
{
  "name": "team-search",
  "description": "Team incident reports and operational decisions",
  "transport": "stdio",
  "command": "npx",
  "args": ["-y", "your-installed-mcp-package"],
  "env": {"API_TOKEN": "${TEAM_SEARCH_TOKEN}"},
  "enabled": true,
  "search_tool": "search",
  "query_arg": "query",
  "extra_args": {"project": "operations"},
  "field_map": {"text": "body", "author": "user.login"},
  "authority_prior": 0.8
}
```

Custom HTTP servers use `"transport": "http"`, `"url": "https://host/mcp"`
and `"headers": {"Authorization": "Bearer ${TEAM_SEARCH_TOKEN}"}`. The UI's
header map accepts variable names and supplies the Bearer prefix for
Authorization. Use the registry file for other authentication prefixes.
`env` applies to stdio; `headers` applies to HTTP. The command allowlist is
`npx`, `uvx`, `docker`, `node`, `python`; an absolute executable also requires
`confirmed_absolute_command: true` (the UI includes a confirmation checkbox).
Set `CSE_MCP_SOURCES_FILE` to isolate a registry for another application instance.

Omit `search_tool` to discover a search/query/find/list tool, preferring
`readOnlyHint`. Write-like tool names and tools explicitly marked writable are
rejected even when explicitly configured. Arguments follow the tool's schema;
`query_arg`, `extra_args`, and dotted `field_map` paths cover unusual servers.
Servers requiring mandatory non-query arguments need those in `extra_args`.

Each search spends one retrieval; discovery is free. Connections are reused
and reconnect on the next search after failure. Each MCP call has a 10-second
timeout. Results are capped at 50 records, 250,000 response characters and 4,500
characters per record. Filesystem search reads at most 40 supported text files,
the first 200 lines and 20,000 characters per file, with a 20-second overall
retrieval deadline. Tool calls, arguments with credentials redacted, row counts,
time and errors appear in answer details and trace events. Server errors yield
no records and leave other sources usable. Source URLs are retained in evidence.
MCP citation chips include the server name.

Management endpoints: `GET /api/mcp/sources`, `GET /api/mcp/presets`,
`POST /api/mcp/sources` (add/update, including `enabled`),
`POST /api/mcp/sources/delete` (`name`), and `POST /api/mcp/sources/test`
(`name`, optional `query`; returns tools, selected tool and up to three records).
The application binds to `127.0.0.1`.

See [MCP verification results](docs/mcp-sources-verification.md) for real local
server answers, trace excerpts, credential requirements and limitations.

Uploaded PDFs preserve native text and use local Tesseract OCR for scanned pages.
On Debian/Ubuntu, install `poppler-utils` and `tesseract-ocr`; Pillow is included in
`requirements.txt`. Vision transcription is a fallback when local OCR finds no
text. Scanned PDFs support up to 30 pages; larger scans must be split. Failed
replacements preserve the previously uploaded document. Files can also be
pasted or dropped onto the composer.
Questions referring to an uploaded document run against that file in both
CopyThat and long-context modes. Missing or ambiguous file references ask for an
upload or filename before any model call. Full-document briefings read all parts;
if the retrieval budget ends first, CopyThat reports how much remains instead
of presenting a partial read as a complete summary.

The Pipeline view starts with an empty overview, follows actual activity during
a question, and enables replay only after a recorded answer is selected. Stages
not observed in that run are dimmed. Model connection failures and context-limit
failures appear separately from insufficient evidence.

GitHub can use its hosted read-only MCP endpoint with an environment-backed
Authorization header. Set `query_prefix` to keep search tools scoped to a
repository. A fixed read tool such as `get_file_contents` uses `query_arg: null`
and explicit `owner`, `repo` and `path` arguments; embedded MCP text resources
are included in retrieved evidence.

The Supabase preset scopes the hosted MCP server with `SUPABASE_PROJECT_REF`
and `read_only=true`. Its `list_tables` tool provides public-schema metadata;
SQL execution is not enabled by this connector. `SUPABASE_ACCESS_TOKEN` stays
in the ignored environment file. Credential-bearing URL query strings remain
rejected; only the project/read-only/feature parameters are accepted for the
official Supabase endpoint.

In **MCP Servers → GitHub**, paste a repository URL or `owner/repository` into
**GitHub repository**, then choose **Fetch repository**. CopyThat resolves a
commit and reads source files through the connected MCP server. Progress and
the imported file count appear on the card. Questions then search this indexed
commit snapshot across code and documentation, with links to the source files.
Fetch again to update it. The index persists locally under ignored,
owner-only `mcp_repo_cache/`; no repository code is executed.

Imports support up to 300 text source files, 200 KB per file, and 8 MB total.
Generated directories, binaries and environment-secret files are skipped.
Limits or unreadable files are reported as a partial import. Cached searches
are recorded as `repository_search` trace events, separately from live MCP calls.

In **MCP Servers → gdrive**, paste a Google Drive file link or ID into
**Google Drive file**, then choose **Connect file**. The app verifies access
through the existing OAuth connection and reads file contents with
`gdrive_read_file`. Google Docs, Sheets and Slides use text exports; PDF and
DOCX downloads are decoded and extracted locally. Folder links are rejected.
Content search uses at most 250,000 characters per read, with Drive source links.
Other binary formats are not treated as document text.

In **MCP Servers → supabase**, enter a project URL or project reference and one or
more comma-separated schemas, then choose **Connect project**. Existing token
references are preserved. CopyThat verifies access using read-only `list_tables`
and exposes tables, columns, keys and relationships. This does not enable row
queries or SQL execution. Both controls use the existing local source-change
approval flow and display failed access checks without claiming success.

Each GitHub, Supabase and Drive card includes an expandable **Account repositories**,
**Account projects** or **Account files** list. Listings use the existing connected
credentials and show only accessible resources. GitHub and Supabase account
listings use their read-only account APIs; Drive uses `gdrive_search` through MCP.
Use **Load more** for paginated results and **Refresh** after account access changes.
Choosing an entry fills the existing connection form; connecting or fetching remains
an explicit action. Listing account resources does not switch the active source.

Approval requests appear in a compact popup above the current screen. **Allow once**
and **Deny** keep the existing one-operation approval rules. **Later** hides the
popup without approving it; use the **Devices & approvals** badge to review pending
requests again. Device settings remain in the manually opened panel. Pairing
requests use the same popup, including the matching phone code.

## Remote control

CopyThat runs queries on the laptop. Paired phones share its stored conversations,
streaming answers, citations, usage and queue; closing a tab does not stop a query.
Select the same **Conversation** on both devices. **Stop** cooperatively cancels
the running question at the next progress boundary; a provider request already
in flight may finish before the worker stops. Queued questions then run in order.
Interrupted work is marked as interrupted after a server restart, never rerun.

1. Start `.venv/bin/python -m cse.web --host 0.0.0.0` for the local network,
   or `.venv/bin/python -m cse.web --tunnel` for an HTTPS Cloudflare Quick Tunnel
   (`cloudflared` must already be installed). The default stays `127.0.0.1`.
   `--tunnel` or `CSE_TUNNEL=1` is the operator's explicit startup approval.
2. On the laptop open `http://127.0.0.1:8600`, choose **Connect phone**, and scan
   the QR on the phone. The invitation expires after ten minutes and can be used
   once. For LAN access, both devices must be on the same network. A loopback-only
   server cannot be reached over LAN; use the flag above or the tunnel.
3. Compare the eight-character code on the phone with **Devices & approvals**
   on the laptop. Choose **Approve** there. **Deny** rejects the phone. Approval
   is accepted only through a direct loopback request, never through the tunnel.
4. On each device choose the same conversation, ask questions, and inspect the
   live answer and its evidence. Other questions queue visibly. Voice dictation
   remains available where the browser supports it (usually HTTPS or localhost).
5. In **Devices & approvals** on the laptop, edit device names, inspect pairing
   time, last seen and socket IP, and **Revoke** a device. Revocation immediately
   closes its SSE streams and rejects further requests. Revoking the last device
   requires an **Allow once** confirmation, which that device may also supply.

Risky actions show an approval card with the action, requester and five-minute
expiry. **Allow once** permits exactly that request; **Deny**, expiry and restart
fail closed. This applies to deleting an upload, uploads over 10 MiB, starting
a tunnel from the UI, revoking the last device, and saving MCP configuration.
MCP changes and final MCP confirmation remain laptop-only. The requester waits
for a decision, then retries the exact operation. Changing its contents requires
a new approval. The audit list records action/decision metadata without codes,
tokens, source credentials or uploaded content.

**Devices & approvals** also offers a per-device mute toggle and an explicit
button to enable browser notifications. Connected tabs receive toasts and an
approval badge; background tabs can use the Notifications API after permission
is granted. Web Push is omitted: this implementation has no push service and
cannot notify a closed browser. Telegram and Slack bridges are optional and are
not implemented.

Security model:

- A QR contains only an ephemeral invitation in the URL fragment. It never
  contains a device token or script key. The phone removes the fragment before
  requesting pairing. Only the two pairing screens display the code.
- Device tokens have 256 bits of randomness. Only their SHA-256 hashes persist.
  Tokens travel in HttpOnly, SameSite=Strict cookies, with Secure on tunnel HTTPS
  requests. LAN HTTP is suitable only for a trusted network; use the HTTPS tunnel
  for encrypted transport. The pending phone also has a separate HttpOnly claim
  proof, so knowing or viewing its code cannot steal its device token.
- Pairing uses `secrets`, an unambiguous eight-character alphabet, ten-minute
  expiry, at most three pending requests, one request per socket IP per ten
  minutes, and a one-hour lockout after five invalid link/code attempts. Forwarded
  IPs are not trusted for authentication or rate limits. Through a local tunnel,
  devices share its socket IP and may need to wait between pairing attempts.
- Every application API requires a paired token, direct laptop access, or an
  explicitly enabled script key. The two narrowly scoped pairing bootstrap POSTs
  are the exceptions. Public static assets contain no conversation data.
- Every POST also requires `X-CopyThat-Request: 1`. No permissive CORS is enabled.
  Direct laptop API requests must use a localhost/loopback Host. Do not expose a
  development proxy that makes remote clients appear to originate on loopback.
- `--script-key` explicitly enables a fresh key printed only in the owner's
  terminal. Scripts send `X-CopyThat-Key` and the POST header above. It is disabled
  by default; omit the flag to disable it. Old URL-key and key-cookie links no
  longer authenticate. Scripts cannot decide approvals.
- `reports/remote/` is gitignored and owner-only (0700 directory, 0600 files).
  Conversations and the most recent 256 events per session persist locally;
  reconnect uses `Last-Event-ID`, falling back to a full snapshot when needed.
  SSE has 15-second heartbeats, bounded subscriber queues and a three-connection
  limit per device. A session permits 500 messages and 20 waiting questions.
  Pairing invitations, codes, pending claim proofs and unused approvals are
  memory-only and expire on restart. Run one CopyThat server per report directory.

The implementation in `cse/remote/` ports pairing, thread-safe event delivery,
SSE framing, fan-out, generic status messages and Allow once / Deny ideas from
[NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)
(`gateway/pairing.py`, `gateway/platforms/api_server.py`, `gateway/stream_events.py`,
`gateway/stream_dispatch.py`, `tools/approval.py`, `gateway/status_phrases.py`),
MIT licensed, copyright Hermes Agent contributors. CopyThat imports no Hermes
code or runtime and never writes to the Hermes installation.

Validation uses fake model clients, clocks and tunnels; it does not contact chat
services or create a public tunnel:

```bash
.venv/bin/pytest -q
cd frontend && npm run build
# In another terminal, from the repository root:
.venv/bin/python -m tests.browser_server
# From frontend/ (use CSE_CHROMIUM_PATH if Chromium is installed elsewhere):
CSE_BROWSER_URL=http://127.0.0.1:8613 npx playwright test remote.spec.ts stream-parser.spec.ts
```

## Memory

CopyThat shares saved facts and preferences across all conversations, datasets,
and paired devices on the same server. Start `.venv/bin/python -m cse.web`, then
open **Memory** in the header. Add or search facts, edit them inline, pin them,
delete them, or confirm **Forget everything** to remove saved facts and cached
answers. Existing conversations and their historical answers remain in chat.

Start a message with **remember**, **note that**, or **from now on** to save the
text after that trigger. For example, `Remember: Priya means Priya Sharma in
Platform`. CopyThat acknowledges it without retrieval or model calls. Use
**Remember this** on a user message or answer to save its full text. Nothing else
is silently captured as a user fact. Saved identity context can resolve a later
ambiguous question; memory evidence uses brain citation chips such as `[MEM-3]`.
Memories have authority 0.95 and freshness based on their last edit date.

**Use memory** controls capture, retrieval, and answer reuse. Explicit saves and
management remain available while it is off. **Reuse checked answers** separately
controls answer reuse. Eligible answers use exact normalized question matching or
FTS candidates with token-set intersection/union of at least 0.85, within the same
dataset and answer mode. A hit shows **From memory · checked <time>** and spends
zero model tokens. Each reuse refreshes connector searches and verifies citation
contents/dates, source membership, and topic search results. New or changed topic
records, vanished citations, failed or truncated freshness checks force a normal
run. Clarifications, withheld answers and answers with unresolved conflicts are
never reused. Reuse fails closed with enabled MCP sources, whose adapter cannot
currently certify freshness after transport failures. Trace events record
`memory_hit` or `memory_miss` and the reason.

Storage is SQLite with FTS5 in the gitignored `reports/memory.db`, owner-only
(0600). A custom report directory relocates it alongside the other local stores.
Remote devices may read, add and edit; remote delete/clear requests require the
existing **Allow once / Deny** approval flow, bound to the exact operation.
The laptop can delete directly. IDs are `MEM-<n>` and are never recycled.

Authenticated endpoints: `GET /api/memory` (optional `?q=`), `POST /api/memory`
(`text`, optional `pinned` and `source`; include `id` to update),
`POST /api/memory/delete` (`id`), `POST /api/memory/clear`, and
`POST /api/memory/settings` (boolean `enabled`, `answer_reuse`). POSTs require
`X-CopyThat-Request: 1`, as do other application APIs.

Deterministic coverage uses fake models and real SQLite/HTTP/SSE:

```bash
.venv/bin/pytest -q
cd frontend && npm run build
# In another terminal from the repository root:
.venv/bin/python -m tests.browser_server
# From frontend/; optionally set CSE_CHROMIUM_PATH to an installed Chrome:
CSE_BROWSER_URL=http://127.0.0.1:8613 npx playwright test memory.spec.ts
```
