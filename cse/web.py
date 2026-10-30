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
from cse.memory import MemoryStore, MemoryConnector, capture_text
from cse.types import Result
from cse.trace import Trace
from cse.sql_agent import SQLAgent
from cse.long_context import LongContext
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from cse.uploads import MAX_BYTES, UploadStore, UploadsConnector
from cse.mcp_sources import McpSourceRegistry, McpSourcesConnector, presets
from cse.ui_data import evidence_rows, ranking_rows, round_rows, support_history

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
_MEMORY_STORES: dict = {}
_STORE_LOCK = threading.Lock()


def _memory_store(settings):
    path = (Path(settings.report_dir) / "memory.db").resolve()
    with _STORE_LOCK:
        if path not in _MEMORY_STORES:
            _MEMORY_STORES[path] = MemoryStore(path)
        return _MEMORY_STORES[path]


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
        remote_state=None,
    ) -> None:
        self.settings = settings
        self.uploads = _upload_store(settings)
        self.mcp_registry = mcp_registry if mcp_registry is not None else McpSourceRegistry()
        self.memory = _memory_store(settings)
        self.connector = MemoryConnector(McpSourcesConnector(UploadsConnector(connector, self.uploads), self.mcp_registry), self.memory)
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
        from cse.remote.sessions import Sessions
        from cse.remote.pairing import Pairing
        from cse.remote.approvals import Approvals
        if remote_state:
            self.sessions, self.pairing, self.approvals = remote_state
        else:
            self.sessions = Sessions(settings.report_dir / 'remote')
            if not self.sessions.list():
                self.sessions.create()
            self.pairing = Pairing(settings.report_dir / 'remote', self.sessions.broadcast)
            self.approvals = Approvals(settings.report_dir / 'remote', self.sessions.broadcast)
        self.access_key: str | None = None  # optional scripted access, disabled by default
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
                self.datasets[dataset] = WebApp(settings, connector, self.combiner, self.make_decider, self.make_llm, self.today, mcp_registry=self.mcp_registry, remote_state=(self.sessions, self.pairing, self.approvals))
            return self.datasets[dataset]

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
        from cse.remote.pairing import digest
        with self.pairing.lock:
            self.pairing.cleanup()
            invitation = getattr(self, '_pair_link', None)
            if not invitation or digest(invitation) not in self.pairing.links:
                invitation = self._pair_link = self.pairing.link()
        active_url += "/#pair=" + invitation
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

        # Capture once even in Compare; every mode skips retrieval and model calls.
        if capture_text(question):
            system, _ = self._system('engine', False)
            result, trace = system.run(question, budget)
            response = {name: self._response(name, result, trace, False) for name in names}
            if result.remembered:
                self.sessions.broadcast('memory', {'kind': 'saved', 'id': result.citations[0]})
            if progress:
                for name, out in response.items():
                    progress('system_done', {'system': name, 'response': out})
            return response if mode == 'compare' else response[mode]

        def run(name: str):
            if name != 'engine':
                hit, reason = self.memory.reuse(question, self.settings.dataset + ':' + name, self.connector)
                if hit:
                    from datetime import datetime
                    checked = datetime.now().astimezone().isoformat(timespec='seconds')
                    trace = Trace(question, name)
                    trace.add('memory_hit', reason=reason)
                    result = Result(question=question, action='answered', answer=hit['answer'], citations=hit['citations'],
                                    budget=budget, explanation='From memory · checked ' + checked,
                                    memory_checked=checked, trace_id=trace.id)
                    trace.add('answer', action=result.action, text=result.answer, citations=result.citations)
                    trace.add('result', **result.model_dump(exclude={'question'}))
                    trace.save(self.settings.trace_dir)
                    response = self._response(name, result, trace, False)
                    if progress:
                        progress('system_done', {'system': name, 'response': response})
                    return response
            system, decider = self._system(name, adaptive)
            def notify(event, payload):
                if progress:
                    progress(event, {**payload, "system": name})
            result, trace = system.run(question, budget, progress=notify) if progress else system.run(question, budget)
            if name != 'engine':
                trace.add('memory_miss', reason=reason)
                self.memory.save_answer(result, self.settings.dataset + ':' + name, self.connector, baseline=getattr(system, 'answer_snapshot', None))
                trace.save(self.settings.trace_dir)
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


def key_ok(key: str, headers, query: str = "") -> bool:
    """Script access is explicit, header-only; browser URLs never carry keys."""
    import hmac
    given = headers.get("X-CopyThat-Key", "")
    return bool(given) and hmac.compare_digest(given, key)


def make_handler(app: WebApp, static_dir: Path):
    static_root = static_dir.resolve()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _json(self, code: int, body: dict, headers=None) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0 or length > 64_000:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("request body must be an object")
            return body

        def remote_ip(self):
            # The socket peer is authoritative; forwarded headers are untrusted.
            return getattr(self, 'client_address', ('127.0.0.1', 0))[0]

        def _guard(self, local_only=False):
            from cse.remote.http import cookie
            local = is_direct_local(self.remote_ip(), self.headers)
            host = self.headers.get('Host', '').split(':')[0]
            if local and host and host not in ('127.0.0.1', 'localhost', '[', '::1'):
                self._json(403, {'error': 'Open CopyThat using localhost on the laptop'})
                return False
            self.actor = 'laptop' if local else app.pairing.authenticate(cookie(self.headers, 'cse_device'), self.remote_ip())
            if not self.actor and app.access_key and key_ok(app.access_key, self.headers):
                self.actor = 'script'
            if not self.actor:
                self._json(401, {'error': 'Pair this device from the laptop'})
                return False
            if local_only and self.actor != 'laptop':
                self._json(403, {'error': 'This action requires the laptop'})
                return False
            return True

        def require_approval(self, action, body, local_only=False):
            from cse.remote.http import binding
            aid = body.get('approval_id')
            if aid is not None and (not isinstance(aid, str) or len(aid) != 32):
                self._json(400, {'error': 'Invalid approval ID'})
                return False
            try:
                approval = app.approvals.require(action, binding(self.path, body), self.actor,
                    aid, local_only, description=action.replace('_', ' ') + (': ' + str(body.get('name', ''))[:255] if body.get('name') else ''))
            except PermissionError:
                self._json(403, {'error': 'Approval denied, expired or already used'})
                return False
            except ValueError:
                self._json(429, {'error': 'Too many approvals'})
                return False
            if approval:
                self._json(202, {'approval_required': approval})
                return False
            return True

        def do_GET(self):
            from cse.remote.http import route
            path = urlsplit(self.path).path
            if path.startswith('/api/'):
                if not self._guard(local_only=path == '/api/network'):
                    return
                from cse.memory_http import route as memory_route
                if memory_route(self, app, 'GET', path):
                    return
                if route(self, app, 'GET', path):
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
            from cse.remote.http import route
            path = urlsplit(self.path).path
            if self.headers.get('X-CopyThat-Request') != '1':
                return self._json(403, {'error': 'X-CopyThat-Request: 1 required'})
            public = path in ('/api/remote/pair/request', '/api/remote/pair/claim')
            if not public and not self._guard(local_only=path.startswith('/api/mcp/sources')):
                return
            self.actor = getattr(self, 'actor', None)
            if self.actor is None and not public:
                return
            if path != '/api/upload':
                try:
                    body = self._body()
                except (ValueError, json.JSONDecodeError, RecursionError):
                    return self._json(400, {'error': 'Invalid JSON'})
                from cse.memory_http import route as memory_route
                if memory_route(self, app, 'POST', path, body):
                    return
                if route(self, app, 'POST', path, body):
                    return
                if path == '/api/uploads/delete' or path == '/api/mcp/sources':
                    action = 'delete_upload' if path == '/api/uploads/delete' else 'change_mcp_source'
                    if not self.require_approval(action, body, local_only=path == '/api/mcp/sources'):
                        return
            if self.path.split("?", 1)[0] == "/api/upload":
                name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._json(400, {'error': 'Invalid length'})
                if len(name) > 255:
                    return self._json(400, {'error': 'Filename too long'})
                if not name or length <= 0 or length > MAX_BYTES:
                    return self._json(400, {"error": "send a file (up to 20 MB) with ?name=<filename>"})
                if length > 10 * 1024 * 1024:
                    import hashlib
                    data = self.rfile.read(length)
                    upload_body = {'name': name, 'size': length, 'sha256': hashlib.sha256(data).hexdigest()}
                    aid = self.headers.get('X-CopyThat-Approval')
                    if aid:
                        upload_body['approval_id'] = aid
                    if not self.require_approval('large_upload', upload_body):
                        return
                else:
                    data = self.rfile.read(length)
                try:
                    chunks = app.uploads.add(name, data,
                                             transcribe=lambda b64: app.make_llm().transcribe_image(b64))
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
                return self._json(200, {"name": Path(name).name, "chunks": chunks, "files": app.uploads.files()})
            if self.path.startswith("/api/mcp/"):
                try:
                    if self.path == "/api/mcp/sources":
                        app.mcp_registry.add({k: v for k, v in body.items() if k != 'approval_id'})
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
                from cse.remote.http import validate_query
                try:
                    body = validate_query(body)
                except (ValueError, TypeError):
                    return self._json(400, {'error': 'Invalid question or settings'})
                question = body['question']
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
                    return self._json(500, {"error": "The search could not finish. Please try again."})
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
    # both require pairing; scripted header-key access is separately opt-in.
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument('--script-key', action='store_true', help='Enable an ephemeral header-only access key for scripts')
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
        print("Tunnel startup approved by explicit --tunnel / CSE_TUNNEL configuration.")
        print("Starting Cloudflare tunnel for remote access...")
        tunnel = CloudflareTunnel(args.port)
        app.tunnel_url = tunnel.start()
        app.tunnel = tunnel

    if args.script_key:
        app.access_key = secrets.token_urlsafe(32)  # required for every request not made on this laptop

    static = Path(__file__).resolve().parents[1] / "web"
    httpd = ThreadingHTTPServer((args.host, args.port), make_handler(app, static))

    local_ip = get_local_ip()
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    local_url = f"http://{display_host}:{args.port}"
    lan_url = f"http://{local_ip}:{args.port}"
    active_mobile_url = app.tunnel_url or lan_url
    # The short-lived invitation is the only secret in the QR, never a device token.
    active_mobile_url += '/#pair=' + app.pairing.link()
    if app.access_key:
        print(f"Script X-CopyThat-Key: {app.access_key}")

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
