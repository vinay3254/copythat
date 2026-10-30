# Codex task: navy/cream palette, and tokens + cost per query

Repo: `context-selection-engine`. Read `README.md` and the previous task `docs/codex-task-database.md` for context. Do not commit (git is read-only in your sandbox); leave changes in the working tree. Tests: `.venv/bin/pytest -q` must pass, add tests for new backend code. `cd frontend && npm run build` must pass.

Rules: never write API keys to tracked files; never show model or vendor names in the UI; offline-safe build; keep `ai-chat-input.tsx` as the prompt input.

## 1. Palette
Replace the current purple/neutral theme with two brand colours:
- **Midnight Navy `#041B4A`**
- **Pearl Cream `#F8F0E1`**

Dark mode: navy-based backgrounds (derive darker and lighter navy steps for background, card, muted, border), cream text and accents. Light mode: cream-based backgrounds (derive cream steps), navy text and accents. Primary buttons, the mode-switch thumb, focus rings, citation chips, the orb, and charts use these two colours and their tints. Outcome colours (ok/info/warn/bad) stay distinguishable but are retuned to sit well on navy and on cream. Text must keep at least 4.5:1 contrast. Update the favicon and orb gradient to navy/cream. Do the theme in `frontend/src/index.css` variables, not hard-coded colours scattered in components.

## 2. Tokens and cost per query
Backend:
- `JevClient` (`cse/jev.py`): accumulate `tokens_in`, `tokens_out` from `usage.input_tokens` / `usage.output_tokens` (cost already comes from `usage.cost`).
- `LLMClient` (`cse/llm.py`): accumulate `tokens_in`, `tokens_out` from `usage.prompt_tokens` / `usage.completion_tokens`. Cost: use `usage.cost` when present; otherwise estimate from new settings `llm_price_in` / `llm_price_out` (USD per 1M tokens, env `LLM_PRICE_IN`, `LLM_PRICE_OUT`, defaults 0.30 and 2.50) and mark it estimated.
- `Result` (`cse/types.py`): add `usage: {decision: {tokens_in, tokens_out, cost_usd}, answer: {tokens_in, tokens_out, cost_usd, estimated: bool}, total_tokens, total_cost_usd}`. Fill it per query in `cse/pipeline.py`, `cse/baseline.py` and `cse/sql_agent.py` as deltas around each run (the clients are shared, like `cost_usd` today). Keep `cost_usd` equal to `total_cost_usd` for compatibility.
- `cse/eval.py`: add average tokens per query to `reports/results.md`.
- Document `LLM_PRICE_IN` / `LLM_PRICE_OUT` in `.env.example`.

UI:
- Under every answer, in the metrics row: total tokens and total cost, e.g. `3,412 tokens · $0.00048`. Hover or tap shows the split: decisions vs answer, input vs output tokens, and "estimated" when the answer cost is estimated.
- In Compare view, both columns show tokens and cost with animated counters, plus a small "x times cheaper / more tokens" comparison line between them.
- Details panel Overview: a compact "Usage" section with the split.

## Done when
- Tests and build pass.
- `python -m cse.web`: in Compare mode, both answers show tokens and cost; the palette is navy/cream in both themes.
- Final message: what changed, any assumptions, anything not done.
