# Codex task: finish for the demo

Repo: `copythat` (folder `context-selection-engine`). The product is now called **CopyThat**. Read `README.md` first. Git is read-only in your sandbox: do not commit; list changed files at the end. `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass at the end; add tests for every behaviour change. Never write API keys to tracked files; never show model or vendor names in the UI. Do not ask questions; state assumptions at the end. Do not download anything.

Do the parts in this order.

## 1. Kafka real dataset
Do `docs/codex-task-kafka-dataset.md`, **including its Addendum** (the ~150k-token slice and the Long-context LLM mode), which overrides earlier parts where they conflict. The raw data is already in `data/raw/kafka/` (docs, KIPs, 12,200 JIRA issues, mailing-list mboxes); `scripts/fetch_kafka.py` is done, `scripts/build_kafka_db.py` is a partial draft you may rewrite. Name the mode "Long-context LLM" in the UI.

## 2. Bugs
- **Yes/no claim questions**: "Do lunch messages establish the Orion timeout?" withholds. It should answer "No — the timeout is established by T-00001 (45 s)". Make the engine bring in the authoritative record for the fact named in the question when the question asks whether some other source establishes or is correct about it, and let the answer writer answer yes/no. Test with fakes; verify live.
- **Compare streams each side independently**: each column must render its answer as soon as that system finishes, not when both are done. The `/api/ask/stream` events already carry `system`; use them. Playwright test with a slow fake for one side.
- **Header cost format**: the session total shows `$0.00000000`. Show at most 5 decimals (or `<$0.00001` for tiny non-zero values) everywhere costs appear.

## 3. Speed
Current engine average is about 6 s. Find where time goes using `latency_breakdown` in traces over the company questions, then reduce it without lowering accuracy (for example: skip the second-source confirmation when the first source's top record is direct and recent and no other source is likely useful; avoid re-scoring unchanged evidence; run independent decision calls in parallel). Report before/after average latency, tokens and accuracy. If accuracy drops, revert that change.

## 4. Fresh numbers and documents
Run, if API credits allow:
- `python -m cse.eval --data data/company --system engine llm-sql B1 --budget 6`
- `python -m cse.eval --data data/kafka --system engine llm-sql long-context --budget 6`
Then update these documents with **only the new measured numbers** and the name **CopyThat** (not "Context Engine" / "Context Selection Engine"), and describe the current UI and modes (Standard LLM, Long-context LLM, CopyThat, Compare; live token counter; datasets):
- `README.md` (results section, modes, datasets, how to run)
- `docs/round1.md`
- `docs/jury-qa.md` (be honest: where CopyThat wins, ties and loses; cost and token comparisons; real-data results)
- `docs/demo-script.md` (rewrite for the current UI and the Kafka dataset; pick 5 demo questions from the real results that show the clearest honest differences, and a backup plan)
- `reports/results.md`, `reports/results_kafka.md`
Also write `docs/slides-update.md`: the exact new text and numbers for each slide of the 12-slide deck (cover, problem, example, users, solution, workflow, evidence, results, novelty, limits, stack, close), with CopyThat as the name, so the deck can be updated by hand.

## Done when
Tests and build pass; the Kafka dataset works in the UI; the documents contain only numbers you measured in this run (say which numbers could not be measured and why). Final message: changed files, results tables for both datasets, latency before/after, assumptions, anything not done.
