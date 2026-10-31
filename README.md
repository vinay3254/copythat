# CopyThat

Answers from trusted context, with citations and a retrieval budget.

Compare CopyThat against a long-context LLM. Inspect evidence, source decisions, live tokens, and costs. Supports uploaded files, MCP sources, saved memories, and phone pairing.

![CopyThat workspace](assets/screenshots/workspace.png)

## Run

```bash
git clone https://github.com/vinay3254/copythat.git
cd copythat
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `OPENROUTER_API_KEY` for decisions; `LLM_BASE_URL`, `LLM_API_KEY`, and `ANSWER_MODEL` for answers in `.env`.

```bash
python -m cse.web
```

Open [localhost:8600](http://localhost:8600). Includes prebuilt UI. Rebuild with `cd frontend && npm ci && npm run build`.

## Screenshots

**Splash**

![Animated CopyThat splash](assets/screenshots/splash.png)

**Compare**

![LLM and CopyThat comparison with token and cost counters](assets/screenshots/compare.png)

**Pipeline**

![Recorded retrieval and evidence pipeline](assets/screenshots/pipeline.png)
