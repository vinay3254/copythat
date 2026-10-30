"""Web UI server (Mimir-style chat front end in web/), standard library only.

    python -m cse.web [--port 8600]

Endpoints:
  GET  /api/meta       sources, examples, model names, decision-layer status
  POST /api/ask        {question, budget?, compare?: ["B1","B0"], adaptive?: bool}
  POST /api/feedback   {trace_id, helpful}
  GET  /api/trace/<id> the full trace
  GET  /<file>         static files from web/
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from cse import trace as trace_store
from cse.adaptive import SourcePriors
from cse.baseline import NaiveBaseline, make_b1
from cse.calibrate import Combiner
from cse.config import Settings
from cse.pipeline import Engine
from cse.sql_agent import SQLAgent
from cse.long_context import LongContext
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from cse.uploads import MAX_BYTES, UploadStore, UploadsConnector
from cse.mcp_sources import McpSourceRegistry, McpSourcesConnector, presets
from cse.ui_data import evidence_rows, ranking_rows, round_rows, support_history
import secrets
from cse.auth import (
    AuthStore,
    AuthUser,
    get_session_id_from_headers,
    get_oauth_state_from_headers,
    get_google_auth_url,
    exchange_google_code,
    get_github_auth_url,
    exchange_github_code,
)

EXAMPLES = [
    {"title": "Conflicting sources", "question": "What is the API rate limit per key?"},
    {"title": "Outdated doc", "question": "What is the current login session timeout?"},
    {"title": "Root cause", "question": "What caused slow logins and has it been fixed?"},
    {"title": "Vague question", "question": "Is it fixed?"},
    {"title": "Two meanings", "question": "What is the status of Atlas?"},
    {"title": "Not in the data", "question": "What is the company's parental leave policy?"},
]
MAX_QUESTION = 4000  # long multi-part research questions are allowed


_STORES: dict = {}


def _upload_store(settings) -> UploadStore:
    """One upload store per report directory, shared by every dataset."""
    path = Path(settings.report_dir) / "uploads.db"
    if path not in _STORES:
        _STORES[path] = UploadStore(path)
    return _STORES[path]


class WebApp:
    def __init__(
        self,
        settings: Settings,
        connector,
        combiner: Combiner,
        make_decider: Callable[[], object],
        make_llm: Callable[[], object],
        today: date | None = None,
        mcp_registry: McpSourceRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.uploads = _upload_store(settings)
        self.auth = AuthStore(settings.report_dir / "auth.db")
        self.mcp_registry = mcp_registry if mcp_registry is not None else McpSourceRegistry()
        self.connector = McpSourcesConnector(UploadsConnector(connector, self.uploads), self.mcp_registry)
        self.combiner = combiner
        self.make_decider = make_decider
        self.make_llm = make_llm
        self.today = today
        self.priors_path = settings.report_dir / "priors.json"
        self.priors = SourcePriors.load(self.priors_path)
        self.state_lock = threading.RLock()
        self.datasets = {}
        self.runs: dict[str, dict] = {}  # trace_id -> sources searched and cited, for feedback
        self.jev_disabled = False
        self.port = 8600
        self.tunnel_url: str | None = None
        self.access_key: str | None = None  # set when the server is reachable from other devices
        data_dir = getattr(connector, "data_dir", Path("data/mock"))
        question_file = data_dir / "questions.json"
        questions = json.loads(question_file.read_text()) if question_file.exists() else []
        self.gold = {q["question"]: q for q in questions}
        self.examples = ([{"title": title, "question": q["question"]} for title, q in zip(
            ["Outdated doc", "Duplicate name", "Renamed project", "Chat guess", "Current role", "Not in the data"], questions[:6])]
            if hasattr(connector, "path") else EXAMPLES)
        if settings.dataset == 'kafka':
            chosen = [next((q for q in questions if q['query_type'] == kind), None) for kind in
                      ('changed_default', 'kip', 'ticket', 'mailing_decision', 'counting', 'withheld')]
            self.examples = [{'title': q['query_type'].replace('_', ' ').title(), 'question': q['question']} for q in chosen if q]

    def for_dataset(self, dataset):
        if dataset is None or dataset == self.settings.dataset:
            return self
        if dataset not in ('company', 'company_large', 'kafka', 'mock'):
            raise ValueError('Invalid dataset')
        from cse.connectors import load_connector
        if dataset != 'mock' and not Path('data', dataset + '.db').exists():
            raise ValueError('Dataset unavailable')
        with self.state_lock:
            if dataset not in self.datasets:
                settings = replace(self.settings, dataset=dataset)
                connector = load_connector(settings)
                self.datasets[dataset] = WebApp(settings, connector, self.combiner, self.make_decider, self.make_llm, self.today, mcp_registry=self.mcp_registry)
            return self.datasets[dataset]

    def auth_config(self) -> dict:
        return {
            "google_enabled": bool(self.settings.google_client_id and self.settings.google_client_secret),
            "github_enabled": bool(self.settings.github_client_id and self.settings.github_client_secret),
            "dev_login_allowed": True,
            "auth_required": bool(self.settings.auth_required),
        }

    # ---- API ----------------------------------------------------------

    def meta(self) -> dict:
        return {
            "sources": [s.model_dump() for s in self.connector.sources()],
            "examples": self.examples,
            "dataset": self.settings.dataset,
            "record_count": len(self.connector.records),
            "datasets": [{"id": name, "label": label} for name, label in
                         [('company', 'Company'), ('company_large', 'Company (1M rows)'), ('kafka', 'Apache Kafka (real)')]
                         if Path('data', name + '.db').exists()],
            "jev_model": self.settings.jev_model,
            "answer_model": self.settings.answer_model,
            "budget": self.settings.budget,
            "jev_disabled": self.jev_disabled,
            "priors": self._priors(),
        }

    def network_info(self) -> dict:
        from cse.tunnel import generate_qr_svg, get_local_ip

        local_ip = get_local_ip()
        lan_url = f"http://{local_ip}:{self.port}"
        active_url = self.tunnel_url or lan_url
        if getattr(self, "access_key", None):
            active_url += f"/?key={self.access_key}"
        return {
            "lan_ip": local_ip,
            "port": self.port,
            "lan_url": lan_url,
            "tunnel_url": self.tunnel_url,
            "active_url": active_url,
            "qr_svg": generate_qr_svg(active_url),
        }

    def _priors(self) -> list[dict]:
        return [
            {"source": s.name, "mean": round(self.priors.mean(s.name), 3), "n": int(self.priors.observations(s.name))}
            for s in self.connector.sources()
        ]

    def _prior_snapshot(self):
        with self.state_lock:
            return copy.deepcopy(self.priors)

    def _system(self, name: str, adaptive: bool):
        decider, llm = self.make_decider(), self.make_llm()
        if name == "long_context":
            return LongContext(self.connector, llm, self.settings), decider
        if name == "llm_sql":
            if not hasattr(self.connector, "connect"):
                raise ValueError("Standard LLM requires a SQLite dataset")
            return SQLAgent(self.connector, llm, self.settings), decider
        if name == "engine":
            return Engine(self.connector, decider, llm, self.combiner, self.settings, self.today,
                          priors=self._prior_snapshot() if adaptive else None), decider
        if name == "B1":
            return make_b1(self.connector, decider, llm, self.combiner, self.settings, self.today), decider
        return NaiveBaseline(self.connector, llm, self.settings), decider

    def ask(self, question: str, budget: int | None = None, compare: list[str] | None = None, adaptive: bool = False, mode: str = "engine", progress=None) -> dict:
        if mode not in ("engine", "llm_sql", "long_context", "compare"):
            raise ValueError("Invalid mode")
        names = ["engine", "long_context"] if mode == "compare" else [mode]
        if mode == "engine":
            names += list(dict.fromkeys(c for c in (compare or []) if c in ("B1", "B0")))
        budget = self.settings.budget if budget is None else max(0, min(int(budget), 20))

        def run(name: str):
            system, decider = self._system(name, adaptive)
            def notify(event, payload):
                if progress:
                    progress(event, {**payload, "system": name})
            result, trace = system.run(question, budget, progress=notify) if progress else system.run(question, budget)
            primary = getattr(decider, "primary", None)
            disabled = bool(primary is not None and primary.disabled)
            response = self._response(name, result, trace, disabled)
            if progress:
                progress('system_done', {'system': name, 'response': response})
            return response

        with ThreadPoolExecutor(max_workers=len(names)) as pool:
            runs = dict(zip(names, pool.map(run, names)))
        if mode == "compare":
            return runs
        response = runs.pop(mode)
        response["comparisons"] = [{"system": n, "result": r["result"]} for n, r in runs.items()]
        return response

    def _response(self, mode, result, trace, disabled):
        if mode == "engine":
            self.jev_disabled = disabled
        records = getattr(self.connector, "records", {})
        searched = list(dict.fromkeys(e["source"] for e in trace.of_type("retrieve")))
        cited_sources = [records[c].source for c in result.citations if c in records]
        with self.state_lock:
            self.runs[trace.id] = {"searched": searched, "cited_sources": cited_sources}
            while len(self.runs) > 1000:
                self.runs.pop(next(iter(self.runs)))
        amb = trace.of_type("ambiguity")
        response = {
            "mode": mode,
            "sql": [{k: e[k] for k in ("query", "rows", "error", "ms")} for e in trace.of_type("sql")],
            "rows_read": sum(len(e.get("rows", e.get("returned", []))) for e in trace.of_type("sql") + trace.of_type("retrieve")) + sum(e["records"] for e in trace.of_type("corpus")),
            "result": result.model_dump(),
            "ambiguity": amb[0]["p_ambiguous"] if amb else None,
            "thresholds": {"ambiguity": self.settings.ambiguity_threshold, "floor": self.settings.source_floor},
            "ranking": ranking_rows(trace, self.settings.source_floor),
            "rounds": round_rows(trace),
            "evidence": evidence_rows(trace, records, result.citations),
            "history": support_history(trace),
            "conflicts": [p for e in trace.of_type("conflict") for p in e["pairs"]],
            "fallbacks": len(trace.of_type("decider_switch")),
            "jev_disabled": disabled,
            "records": {c: records[c].model_dump(mode="json") for c in result.citations if c in records},
            "trace": [{k: v for k, v in e.items() if k != "ts"} for e in trace.events],
            "comparisons": [],
        }
        gold = self.gold.get(result.question)
        if gold:
            expected = set(gold["gold_evidence"])
            response["gold"] = {"expected_action": gold["expected_action"], "answer": gold["answer"],
                                "correct_citations": (result.action == gold["expected_action"] if gold["expected_action"] in ("clarify", "withheld") else set(result.citations) == expected)}
        return response

    def feedback(self, trace_id: str, helpful: bool) -> dict:
        run = self.runs.get(trace_id)
        if run is None:
            for child in list(self.datasets.values()):
                if trace_id in child.runs:
                    return child.feedback(trace_id, helpful)
            raise KeyError(trace_id)
        with self.state_lock:
            self.priors.feedback(run["searched"], run["cited_sources"], helpful)
            self.priors.save(self.priors_path)
        return {"ok": True, "priors": self._priors()}

    def trace(self, trace_id: str) -> dict:
        return trace_store.load(self.settings.trace_dir, trace_id)


FORWARD_HEADERS = ("cf-ray", "cf-connecting-ip", "x-forwarded-for", "forwarded")


def is_direct_local(client_ip: str, headers) -> bool:
    """A request from this laptop itself, not relayed by the tunnel or sent by another device."""
    lower = {k.lower() for k in headers.keys()}
    return client_ip in ("127.0.0.1", "::1") and not any(h in lower for h in FORWARD_HEADERS)


def key_ok(key: str, headers, query: str) -> bool:
    """Access key from a cookie, the X-CopyThat-Key header, or ?key= in the URL."""
    import hmac
    from http.cookies import SimpleCookie

    given = headers.get("X-CopyThat-Key") or parse_qs(query).get("key", [""])[0]
    if not given and headers.get("Cookie"):
        cookie = SimpleCookie()
        try:
            cookie.load(headers.get("Cookie"))
        except Exception:
            return False
        given = cookie["cse_key"].value if "cse_key" in cookie else ""
    return bool(given) and hmac.compare_digest(given, key)


def make_handler(app: WebApp, static_dir: Path):
    static_root = static_dir.resolve()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _json(self, code: int, body: dict) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 64_000:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("request body must be an object")
            return body

        def _current_user(self) -> AuthUser | None:
            session_id = get_session_id_from_headers(self.headers)
            return app.auth.get_user_by_session(session_id) if session_id else None

        def _guard(self, local_only: bool = False, require_auth: bool = True) -> bool:
            """True when the request may proceed; otherwise an error response has been sent."""
            local = is_direct_local(getattr(self, "client_address", ("127.0.0.1", 0))[0], self.headers)
            if local_only and not local:
                self._json(403, {"error": "MCP sources can only be changed on this computer"})
                return False
            key = getattr(app, "access_key", None)
            if key and not local and not key_ok(key, self.headers, urlsplit(self.path).query):
                self._json(401, {"error": "access key required: open the link shown in the CopyThat terminal"})
                return False
            if app.settings.auth_required and require_auth:
                user = self._current_user()
                if not user:
                    self._json(401, {"error": "Authentication required", "code": "AUTH_REQUIRED"})
                    return False
            return True

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            is_public_api = path.startswith("/api/auth/") or path == "/api/network"
            if path.startswith("/api/") and not is_public_api and not self._guard():
                return
            if path == "/api/auth/config":
                return self._json(200, app.auth_config())
            if path == "/api/auth/user":
                user = self._current_user()
                return self._json(200, {"authenticated": bool(user), "user": user.to_dict() if user else None})
            if path == "/api/auth/login/google":
                if not (app.settings.google_client_id and app.settings.google_client_secret):
                    return self._json(400, {"error": "Google OAuth is not configured in .env"})
                state = secrets.token_urlsafe(24)
                host = self.headers.get("Host", f"127.0.0.1:{app.port}")
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https" or app.tunnel_url) else "http"
                redirect_uri = f"{proto}://{host}/api/auth/callback/google"
                auth_url = get_google_auth_url(app.settings.google_client_id, redirect_uri, state)
                self.send_response(302)
                self.send_header("Set-Cookie", f"cse_oauth_state={state}:google; Path=/; HttpOnly; SameSite=Lax; Max-Age=600")
                self.send_header("Location", auth_url)
                self.end_headers()
                return
            if path == "/api/auth/login/github":
                if not (app.settings.github_client_id and app.settings.github_client_secret):
                    return self._json(400, {"error": "GitHub OAuth is not configured in .env"})
                state = secrets.token_urlsafe(24)
                host = self.headers.get("Host", f"127.0.0.1:{app.port}")
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https" or app.tunnel_url) else "http"
                redirect_uri = f"{proto}://{host}/api/auth/callback/github"
                auth_url = get_github_auth_url(app.settings.github_client_id, redirect_uri, state)
                self.send_response(302)
                self.send_header("Set-Cookie", f"cse_oauth_state={state}:github; Path=/; HttpOnly; SameSite=Lax; Max-Age=600")
                self.send_header("Location", auth_url)
                self.end_headers()
                return
            if path == "/api/auth/callback/google":
                query = parse_qs(urlsplit(self.path).query)
                code = query.get("code", [""])[0]
                state = query.get("state", [""])[0]
                expected_state, _ = get_oauth_state_from_headers(self.headers)
                if not code or not state or state != expected_state:
                    return self._json(400, {"error": "Invalid or expired OAuth state parameter"})
                host = self.headers.get("Host", f"127.0.0.1:{app.port}")
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https" or app.tunnel_url) else "http"
                redirect_uri = f"{proto}://{host}/api/auth/callback/google"
                try:
                    user = exchange_google_code(code, app.settings.google_client_id, app.settings.google_client_secret, redirect_uri)
                    session_id = app.auth.create_session(user)
                    self.send_response(302)
                    self.send_header("Set-Cookie", f"cse_session={session_id}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000")
                    self.send_header("Location", "/")
                    self.end_headers()
                    return
                except Exception as e:
                    return self._json(400, {"error": f"Google authentication failed: {e}"})
            if path == "/api/auth/callback/github":
                query = parse_qs(urlsplit(self.path).query)
                code = query.get("code", [""])[0]
                state = query.get("state", [""])[0]
                expected_state, _ = get_oauth_state_from_headers(self.headers)
                if not code or not state or state != expected_state:
                    return self._json(400, {"error": "Invalid or expired OAuth state parameter"})
                host = self.headers.get("Host", f"127.0.0.1:{app.port}")
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https" or app.tunnel_url) else "http"
                redirect_uri = f"{proto}://{host}/api/auth/callback/github"
                try:
                    user = exchange_github_code(code, app.settings.github_client_id, app.settings.github_client_secret, redirect_uri)
                    session_id = app.auth.create_session(user)
                    self.send_response(302)
                    self.send_header("Set-Cookie", f"cse_session={session_id}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000")
                    self.send_header("Location", "/")
                    self.end_headers()
                    return
                except Exception as e:
                    return self._json(400, {"error": f"GitHub authentication failed: {e}"})
            if not path.startswith("/api/") and getattr(app, "access_key", None) and \
                    not is_direct_local(getattr(self, "client_address", ("127.0.0.1", 0))[0], self.headers):
                query_key = parse_qs(urlsplit(self.path).query).get("key", [""])[0]
                if query_key and key_ok(app.access_key, {}, urlsplit(self.path).query):
                    self.send_response(302)  # remember the key in a cookie, drop it from the address bar
                    self.send_header("Set-Cookie", f"cse_key={query_key}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400")
                    self.send_header("Location", path or "/")
                    self.end_headers()
                    return
                if not self._guard():
                    return
            if path == "/api/mcp/sources":
                return self._json(200, {"sources": app.mcp_registry.list()})
            if path == "/api/mcp/presets":
                return self._json(200, {"presets": presets()})
            if path == "/api/network":
                return self._json(200, app.network_info())
            if path == "/api/uploads":
                return self._json(200, {"files": app.uploads.files()})
            if path == "/api/meta":
                try:
                    dataset = parse_qs(urlsplit(self.path).query).get('dataset', [None])[0]
                    return self._json(200, app.for_dataset(dataset).meta())
                except (ValueError, OSError):
                    return self._json(400, {"error": "Dataset unavailable"})
            if path.startswith("/api/trace/"):
                tid = path.rsplit("/", 1)[-1]
                if not tid.replace("-", "").isalnum():
                    return self._json(400, {"error": "bad trace id"})
                try:
                    return self._json(200, app.trace(tid))
                except FileNotFoundError:
                    return self._json(404, {"error": "no such trace"})
            target = (static_root / (path.lstrip("/") or "index.html")).resolve()
            if not target.is_relative_to(static_root):
                return self._json(403, {"error": "forbidden"})
            if not target.is_file():
                return self._json(404, {"error": "not found"})
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/auth/logout":
                session_id = get_session_id_from_headers(self.headers)
                if session_id:
                    app.auth.delete_session(session_id)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", "cse_session=; Path=/; HttpOnly; Max-Age=0")
                self.send_header("Content-Length", "11")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
                return
            if path == "/api/auth/dev-login":
                try:
                    body = self._body() if self.headers.get("Content-Length") else {}
                except Exception:
                    body = {}
                name = body.get("name") or "Dev User"
                email = body.get("email") or "dev@local.copythat"
                user = AuthUser(id=f"dev:{secrets.token_hex(4)}", name=name, email=email, avatar_url=None, provider="dev")
                session_id = app.auth.create_session(user)
                data = json.dumps({"authenticated": True, "user": user.to_dict()}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", f"cse_session={session_id}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if not self._guard(local_only=path.startswith("/api/mcp/sources")):
                return
            if self.path.split("?", 1)[0] == "/api/upload":
                name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
                length = int(self.headers.get("Content-Length") or 0)
                if not name or length <= 0 or length > MAX_BYTES:
                    return self._json(400, {"error": "send a file (up to 20 MB) with ?name=<filename>"})
                try:
                    chunks = app.uploads.add(name, self.rfile.read(length),
                                             transcribe=lambda b64: app.make_llm().transcribe_image(b64))
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
                return self._json(200, {"name": Path(name).name, "chunks": chunks, "files": app.uploads.files()})
            try:
                body = self._body()
            except (ValueError, json.JSONDecodeError):
                return self._json(400, {"error": "invalid JSON"})
            if self.path.startswith("/api/mcp/"):
                try:
                    if self.path == "/api/mcp/sources":
                        app.mcp_registry.add(body)
                        return self._json(200, {"sources": app.mcp_registry.list()})
                    if self.path == "/api/mcp/sources/delete":
                        app.mcp_registry.remove(str(body.get("name", "")))
                        return self._json(200, {"sources": app.mcp_registry.list()})
                    if self.path == "/api/mcp/sources/test":
                        name = str(body.get("name", ""))
                        if name not in app.mcp_registry.entries:
                            raise ValueError("Unknown MCP source; save it before testing")
                        query = str(body.get("query", "context"))[:MAX_QUESTION]
                        return self._json(200, app.mcp_registry.test(name, query))
                except (ValueError, TypeError, KeyError, OSError):
                    return self._json(400, {"error": "Invalid MCP configuration. Check command, argument list, transport and environment references."})
            if self.path in ("/api/ask", "/api/ask/stream"):
                question = str(body.get("question", "")).strip()
                if not question or len(question) > MAX_QUESTION:
                    return self._json(400, {"error": f"question must be 1-{MAX_QUESTION} characters"})
                try:
                    request_app = app.for_dataset(body.get('dataset'))
                except (ValueError, OSError):
                    return self._json(400, {"error": "Dataset unavailable"})
                mode = body.get("mode", "engine")
                if mode not in ("engine", "llm_sql", "long_context", "compare"):
                    return self._json(400, {"error": "mode must be engine, llm_sql, long_context, or compare"})
                if mode in ("llm_sql", "compare") and not hasattr(request_app.connector, "connect"):
                    return self._json(400, {"error": "Standard LLM requires a SQLite dataset"})
                compare = [str(c) for c in body.get("compare", [])][:2]
                if self.path.endswith('/stream'):
                    try:
                        budget = body.get('budget')
                        if budget is not None:
                            budget = int(budget)
                    except (TypeError, ValueError):
                        return self._json(400, {"error": "invalid budget"})
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                    self.send_header('Cache-Control', 'no-cache')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    self.close_connection = True
                    write_lock = threading.Lock()
                    def send(event, payload):
                        data = f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n".encode()
                        with write_lock:
                            self.wfile.write(data)
                            self.wfile.flush()
                    try:
                        out = request_app.ask(question, budget, compare, bool(body.get('adaptive')), mode=mode, progress=send)
                        send('done', out)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    except Exception:
                        try:
                            send('error', {"error": "The search could not finish. Please try again."})
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                    return
                try:
                    return self._json(200, request_app.ask(question, body.get("budget"), compare, bool(body.get("adaptive")), mode=mode))
                except Exception as exc:  # report, don't crash the server mid-demo
                    return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
            if self.path == "/api/uploads/delete":
                app.uploads.delete(str(body.get("name", "")))
                return self._json(200, {"files": app.uploads.files()})
            if self.path == "/api/feedback":
                try:
                    return self._json(200, app.feedback(str(body.get("trace_id", "")), bool(body.get("helpful"))))
                except KeyError:
                    return self._json(404, {"error": "unknown answer"})
            return self._json(404, {"error": "not found"})

    return Handler


def main(argv: list[str] | None = None) -> None:
    import os
    from cse.connectors import load_connector
    from cse.jev import default_decider
    from cse.llm import LLMClient
    from cse.tunnel import CloudflareTunnel, get_local_ip, print_terminal_qr

    ap = argparse.ArgumentParser(description="Serve the Mimir-style web UI.")
    ap.add_argument("--port", type=int, default=8600)
    # Safe default: this laptop only. Use --host 0.0.0.0 for the local network or --tunnel for a public link;
    # both require the access key printed at start-up.
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--tunnel", action="store_true", help="Launch Cloudflare tunnel for remote mobile access")
    args = ap.parse_args(argv)
    s = Settings()
    path = s.report_dir / "combiner.json"
    combiner = Combiner.load(path) if path.exists() else Combiner()
    app = WebApp(s, load_connector(s), combiner, make_decider=lambda: default_decider(s), make_llm=lambda: LLMClient(s))
    app.port = args.port

    tunnel = None
    import secrets
    enable_tunnel = args.tunnel or os.getenv("CSE_TUNNEL", "0").lower() in ("1", "true", "yes")
    if enable_tunnel:
        print("Starting Cloudflare tunnel for remote access...")
        tunnel = CloudflareTunnel(args.port)
        app.tunnel_url = tunnel.start()

    if enable_tunnel or args.host not in ("127.0.0.1", "localhost", "::1"):
        app.access_key = secrets.token_urlsafe(16)  # required for every request not made on this laptop

    static = Path(__file__).resolve().parents[1] / "web"
    httpd = ThreadingHTTPServer((args.host, args.port), make_handler(app, static))

    local_ip = get_local_ip()
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    local_url = f"http://{display_host}:{args.port}"
    lan_url = f"http://{local_ip}:{args.port}"
    active_mobile_url = app.tunnel_url or lan_url
    if getattr(app, "access_key", None):
        active_mobile_url += f"/?key={app.access_key}"

    print("=" * 60)
    print("CopyThat Server")
    print(f"Local URL:  {local_url}")
    print(f"LAN URL:    {lan_url}")
    if app.tunnel_url:
        print(f"Tunnel URL: {app.tunnel_url} (Active for mobile away from home)")
    print(f"Mobile URL: {active_mobile_url}")
    print("Scan QR code below with phone to open:")
    print_terminal_qr(active_mobile_url)
    print("=" * 60)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel:
            tunnel.stop()


if __name__ == "__main__":
    main()
