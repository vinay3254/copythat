# Codex task: CopyThat Remote (Claude-style remote control)

Repo `copythat` (folder `context-selection-engine`). Read `README.md`, `cse/web.py` (note `is_direct_local`, `key_ok`, `_guard`, the tunnel and access-key code), `cse/tunnel.py`, `frontend/src/App.tsx`, `frontend/src/components/PhoneConnectModal.tsx`. Git is read-only in your sandbox: do not commit; list changed files at the end. `.venv/bin/pytest -q` and `cd frontend && npm run build` must pass; add tests for everything. Never log or print secrets, codes or tokens beyond what the owner must see on the laptop. Do not ask questions; state assumptions at the end.

Reference implementation to port ideas from (MIT licence, keep attribution in a comment and in README): `~/.hermes/hermes-agent/gateway/pairing.py` (pairing codes), `gateway/platforms/api_server.py` (SSE streaming, thread-safe queue), `gateway/stream_events.py` / `stream_dispatch.py` (fan-out of events), `tools/approval.py` (approval choices), `gateway/status_phrases.py`. Port the logic into CopyThat's own modules; do not import Hermes.

Goal: control a running CopyThat from a phone the way Claude Code's Remote Control works: pair securely, see and drive the same live session, approve risky actions, get notified.

## 1. Pairing and devices (`cse/remote/pairing.py`)
- The laptop's "Connect phone" screen shows a QR with a short-lived **pairing link** (no long-term secret in it).
- Opening it on the phone requests pairing and shows a **pairing code**; the laptop shows the same code with **Approve / Deny** (only actions from the laptop itself, `is_direct_local`, can approve).
- On approval the phone receives a **device token** (random, stored as a hash server-side, HttpOnly + SameSite=Strict cookie, Secure when served over the tunnel). Every remote request needs a valid, unrevoked device token; the old single access key becomes the fallback only for scripted access and can be disabled.
- Port Hermes' rules: 8-char codes from an unambiguous alphabet, `secrets` randomness, 10-minute code expiry, max 3 pending, rate limits, lockout after 5 failed attempts, files under `reports/remote/` with 0600 permissions, never log codes or tokens.
- **Devices panel** (laptop): name (from user agent, editable), paired at, last seen, IP, **Revoke** (immediately kills its live connections).

## 2. Shared live sessions (`cse/remote/sessions.py`)
- Sessions are server-side: messages (question, mode, dataset, settings) and results are stored per session (JSON or SQLite under `reports/remote/`), so the phone and the laptop see the **same conversation**, including answers produced while one device was offline.
- `GET /api/sessions`, `POST /api/sessions` (new), `GET /api/sessions/<id>`, and `GET /api/sessions/<id>/events` as **SSE**: every stage, live token update, answer delta, final answer, approval request and device event is broadcast to all devices watching that session (port Hermes' thread-safe queue and SSE framing; heartbeats every 15 s; reconnect with `Last-Event-ID` replay of recent events).
- Asking from either device runs the query once on the laptop and streams to everyone. Only one query runs per session at a time; others queue with a visible "queued" state. Add **Stop** (cancel the running query cleanly).
- The UI on both laptop and phone shows a session list, the live conversation, which device asked each question, and a presence indicator ("Phone connected").

## 3. Remote approvals (`cse/remote/approvals.py`)
- Risky actions require approval from a paired device or the laptop: adding/enabling an MCP source, deleting uploads, starting the tunnel, revoking the last device, and any upload over 10 MB. MCP source changes still require final confirmation **on the laptop** (keep the existing local-only rule); the phone can approve or deny everything else.
- Approval cards show what, who requested it, and choices **Allow once / Deny** (Hermes-style), expire after 5 minutes, and every decision is logged in an audit list (`reports/remote/audit.jsonl`, no secrets).

## 4. Notifications
- In-app: toast + badge on every connected device when an answer is ready, an approval is needed, or a device connects.
- Browser notifications (Notifications API) when the tab is in the background; Web Push only if it works without external services, otherwise skip and say so. Respect a per-device "mute" toggle.

## 5. Phone UI
- Mobile-first layout for the existing app (it is a PWA already): bottom sheet for approvals, large touch targets, works at 375 px, keeps CopyThat's navy/cream design and the existing voice dictation.

## 6. Optional chat bridges (only after 1-5 work and pass)
- `cse/remote/bridges/telegram.py` and `slack.py`: a bot that forwards questions to a session and replies with the answer, citations and cost; pairing via the same code flow; tokens only from env vars (`TELEGRAM_BOT_TOKEN`, `SLACK_BOT_TOKEN`), disabled unless set. Document setup; test with fakes only.

## 7. Security requirements (must hold)
- Nothing remote works without a paired device token (or the explicit scripted key). Revocation is immediate.
- Server default stays `127.0.0.1`; LAN and tunnel remain opt-in flags.
- All new endpoints validate input sizes and types; SSE connections are limited per device; CSRF: state-changing requests require a custom header (`X-CopyThat-Request: 1`) in addition to the cookie.
- Tests: pairing flow (approve, deny, expiry, lockout, rate limit), token required and revocation, MCP edits blocked from the phone, approvals (allow/deny/expire), session sync between two simulated devices, SSE replay after reconnect, stop/cancel, notification events.

## 8. Report
README section "Remote control" (pair, use, revoke; security model; Hermes attribution). Final message: changed files, how to try it (laptop + phone steps), test results, what was skipped (e.g. Web Push), assumptions.
