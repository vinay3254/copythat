# CopyThat

Answers from trusted context, with citations and a retrieval budget. Compare CopyThat against a long-context LLM and inspect where each answer comes from.

![CopyThat workspace](assets/screenshots/workspace.png)

## Run locally

Use Python 3.12. Node.js/npm is needed only to develop or rebuild the frontend; the repository includes a built UI.

```bash
git clone https://github.com/vinay3254/copythat.git
cd copythat
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` before starting. For example, using OpenRouter for both decisions and answers:

```dotenv
OPENROUTER_API_KEY=your-openrouter-key
JEV_MODEL=typesafe/jev-1.13
LLM_BASE_URL=https://openrouter.ai/api
LLM_API_KEY=your-openrouter-key
ANSWER_MODEL=your-provider-model-id
CSE_DATASET=company
```

Replace placeholders with your credentials and an available answer model. Another OpenAI-compatible answer endpoint also works. Set its base URL **without** `/v1/chat/completions`; CopyThat appends that path. Decision requests still use OpenRouter. Project `.env` values override shell variables.

```bash
python -m cse.web
```

Open [localhost:8600](http://localhost:8600). Use the developer login for local testing, or configure Google/GitHub OAuth through `.env`. Login is required by default.

## Use the app

1. Open **Answer settings** in the sidebar. Choose a dataset and mode.
2. Use **Answer from** to restrict sources, or keep **All sources**.
3. Ask a question. Choose Low, Medium, or Max Effort for budgets of 3, 6, or 10 retrieval calls.
4. Read the answer and open citation chips to inspect supporting records.
5. Open **Explore details** or **Pipeline** for source rankings, evidence scores, and execution steps.

| Mode | Behavior |
| --- | --- |
| CopyThat | Ranks sources, retrieves selectively, checks evidence, then writes a cited answer. |
| Long-context LLM / 1M+ | Prepares available records for the answer model; selects a subset when everything exceeds its configured context limit. |
| Compare | Runs both approaches and shows answers, activity, tokens, and costs side by side. |

Try the company dataset:

- `What is the current Orion timeout?`
- `Who owns Starlight now?`
- `Who is Priya Sharma?` — tests duplicate-name clarification.
- `What is the company parental leave policy?` — tests missing evidence.

## How CopyThat works

```text
Question → Memory → Routing → Budgeted retrieval
         → Evidence assessment → Sufficiency check → Cited answer
                                      ↳ Search again / Clarify / Withhold
```

1. **Memory:** checks saved facts and eligible cached answers. Cached answers are reused only after validating their evidence against current sources.
2. **Routing:** checks ambiguity and ranks sources by expected usefulness. TypeSafe Jev handles structured decisions; a rule-based fallback is available.
3. **Retrieval:** searches ranked sources within the call budget. SQLite sources use full-text search; enabled MCP connections and uploaded files can supply additional records.
4. **Evidence assessment:** scores relevance, directness, authority, and freshness. Older evidence may be superseded; conflicting claims are checked before answering.
5. **Sufficiency:** continues searching when needed, requests clarification for ambiguity, or withholds when support is insufficient.
6. **Answer writing:** an LLM writes from accepted evidence with record citations. Outcomes include answered, sources disagree, needs clarification, and not enough evidence.

The pipeline records these decisions. Replay shows the selected execution; live stages update while a question runs. The visualizer follows the app's light/dark theme.

## Read the metrics

| Display | Meaning |
| --- | --- |
| `P=0.46` beside a source | Estimated usefulness for this question, **not answer correctness**. |
| Searched / skipped | Sources queried or left unused. |
| `2/6 retrievals` | Two search calls used from a six-call budget. |
| Rows read | Records read during retrieval or context preparation. |
| Tokens | Combined model input and output, including decision and answer stages. |
| Cost | Reported model cost, or an estimate when provider cost is unavailable. |
| Citations | Evidence records referenced by the answer. |
| Time | End-to-end response duration. |

Top-bar **LLM** and **CopyThat** counters show separate conversation totals, including live work. They persist when reopening a chat and reset for a new chat. Answer cards show usage for that answer. Configure `LLM_PRICE_IN` and `LLM_PRICE_OUT` for fallback answer-cost estimates in USD per million tokens.

## Files, memory, and connections

- **Uploads:** use the composer `+`, drag files, or paste files. Supports PDF, DOCX, text, Markdown, CSV, JSON, logs, and common images. Ask `Summarize the uploaded document`; name the file when several are present. Scanned PDFs need local Poppler (`pdftoppm`) and Tesseract; image understanding can use `VISION_MODEL`.
- **Memory:** say `Remember: Priya means Priya Sharma in Platform`, or click **Remember this**. Manage facts, pins, and answer reuse in **Memory**. Saving a fact does not make it externally verified.
- **MCP Servers:** add/configure a connection, set referenced credentials in `.env`, and test it. Enabled sources participate in retrieval; available operations depend on the connector.
- **Phone:** open **Devices → Connect phone**, scan the QR code, compare pairing codes, and approve on the laptop. For access outside your network, start `python -m cse.web --tunnel`.
- **Chats:** use sidebar history to switch conversations; close/reopen the sidebar with its toggle.

## Data and local storage

| Path | Contents |
| --- | --- |
| `data/company.db` | Included synthetic company data: people, projects, tickets, docs, and messages. |
| `data/kafka.db` | Kafka dataset, when built locally; not included in Git. See `python scripts/build_kafka_db.py --help`. |
| `data/company/questions.json` | Sample company questions and expected answers. |
| `reports/memory.db` | Saved facts and validated reusable answers. |
| `reports/uploads.db` | Uploaded document chunks and images. |
| `reports/remote/` | Conversations, pairing, and remote-control state. |
| `traces/` | Recorded question execution traces. |

A custom `CSE_REPORT_DIR` relocates local stores. Markdown documents under `docs/` are ignored by Git.

## Development and checks

Keep the Python backend running, then start the frontend in another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Vite proxies `/api` to the backend on port 8600. To update the UI served by Python:

```bash
cd frontend
npm run build
```

Other entry points, from the repository root:

```bash
python -m cse "What is the current Orion timeout?" --budget 6
python -m cse.mcp_server
python -m cse.eval --data data/company --system engine --budget 6
.venv/bin/pytest -q
```

For browser checks, set `AUTH_REQUIRED=0` in `.env` for the local test server, then run `.venv/bin/python -m tests.browser_server` in one terminal. In another:

```bash
cd frontend
CSE_BROWSER_URL=http://127.0.0.1:8613 npx playwright test
```

Install Playwright's Chromium first with `npx playwright install chromium`, or set `CSE_CHROMIUM_PATH` to an installed Chromium executable.

## Screenshots

**Splash**

![Animated CopyThat splash](assets/screenshots/splash.png)

**Compare**

![LLM and CopyThat comparison with token and cost counters](assets/screenshots/compare.png)

**Pipeline**

![Recorded retrieval and evidence pipeline](assets/screenshots/pipeline.png)
