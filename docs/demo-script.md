# Live Demo Script (about 4 minutes)

## Before the demo

```bash
cd ~/context-selection-engine
.venv/bin/pytest -q                      # expect all tests to pass
.venv/bin/python -m cse "What is the API rate limit per key?"   # warm-up; checks Jev and the answer model
.venv/bin/streamlit run app.py           # opens http://localhost:8501
```

Checklist:
- [ ] OmniRoute is running (`ss -ltn | grep 20128`)
- [ ] Jev key in `.env` has credit (the sidebar shows a warning if Jev fell back to rules)
- [ ] Sidebar: budget 6, compare against **B1 baseline**, adaptive priors **off**
- [ ] Run every example once beforehand so the first live call is not the slowest
- [ ] Have `docs/workflow.png` and `reports/results.md` open in tabs as backup

## Flow

### 1. Conflicting sources (90 s): the main story
Click **Conflicting sources**, then **Run**.

> "Three records disagree on the API rate limit: an old doc says 100 a minute, an intern in chat says 60, and a ticket from two weeks ago says 120."

- Answer card: **"120 requests per minute per API key [T-09]"**, 2 of 6 calls.
- Tab **1 · Before retrieval**: "Before searching, it ranked sources. Docs looked most useful; chat looked least."
- Tab **2 · After retrieval**: "It found the doc, felt sure, but checked one more source before stopping, and found the newer ticket. The doc lost the conflict: its credibility is 0.13 against the ticket's 0.76 because it is older and was replaced."
- Point at the **status** column: *cited*, *lost conflict to T-09*.

### 2. Vague question (30 s)
Click **Vague question** ("Is it fixed?"), **Run**.

> "It doesn't search at all. Zero calls. It asks what 'it' means instead of guessing."

### 3. Not in the data (30 s)
Click **Not in the data** (parental leave), **Run**.

> "Nothing in our sources covers this, so it withholds and says what it searched. No made-up answer."

### 4. Compare systems (45 s)
Back on the rate-limit question, open tab **3 · Compare systems**.

> "Same question, same budget. B1 is our engine with only the source ranking removed. Across 20 practice questions the engine scored 0.95 against B1's 0.90, with fewer calls: 2.4 against 3."

Open `reports/results.md` if asked for the full table.

### 5. Trace (30 s)
Tab **4 · Full trace**.

> "Every decision is an event with an id and a parent, so a judge can replay exactly why each source was picked and each record trusted."

### 6. Close (15 s)
> "Smarter about where to look, honest about what to trust, and willing to say 'I don't know'. It also runs as an MCP server, so any agent can use it."

## If something breaks

| Problem | What to do |
|---|---|
| Jev out of credit | The engine switches to rules automatically and the sidebar says so. Say: "Our fallback kept it running; here are the Jev results from our evaluation," and show `reports/results.md`. |
| Answer model fails | The card says "Answer generation failed" and still lists the evidence it found. Show tab 2. |
| Slow response | Talk through tab 1 while it loads; typical answers take 3–5 seconds. |
| Laptop or network down | Show `docs/workflow.png`, `reports/results.md`, and a saved trace from `traces/`. |
