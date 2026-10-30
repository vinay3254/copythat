"""User-configured MCP context sources. Credentials are resolved only at connection time."""
from __future__ import annotations

import asyncio
import copy
import datetime as dt
import hashlib
import json
import os
import re
import threading
import time
from collections import ChainMap
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from dotenv import dotenv_values
from mcp import Client, StdioServerParameters

from cse.search import BM25Index
from cse.types import Record, Source
from cse.uploads import chunk_text

ROOT = Path(__file__).resolve().parents[1]
TRACE = ContextVar('mcp_trace', default=None)
VAR = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')
SAFE_ENV = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "XDG_RUNTIME_DIR", "SYSTEMROOT", "APPDATA")


def base_env() -> dict:
    """Only basic system variables: an MCP server never sees CopyThat's own API keys,
    just the variables configured for it."""
    return {k: os.environ[k] for k in SAFE_ENV if k in os.environ}


WRITE = re.compile(r'create|update|delete|post|send|write|push|merge|add|remove|edit|comment|react|reset|checkout|commit|move|rename|execute|mark|upload|append|insert|patch', re.I)
MAX_RESULT = 250_000
MAX_ROWS = 50


def environment():
    return {**dotenv_values(ROOT / '.env'), **os.environ}


def substitute(value, values=None):
    values = environment() if values is None else values
    if isinstance(value, dict):
        return {k: substitute(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute(v, values) for v in value]
    if not isinstance(value, str):
        return value
    def replace(match):
        key = match[1]
        if not values.get(key):
            raise ValueError(f'Missing environment variable: {key}')
        return str(values[key])
    return VAR.sub(replace, value)



def _secret_values(config):
    values = environment()
    names = {key for key in values if re.search(r'token|secret|password|api.?key', key, re.I)}
    # Credential references are sensitive regardless of their process variable name.
    for section in ('env', 'headers', 'extra_args'):
        for key, value in config.get(section, {}).items():
            if section != 'extra_args' or key not in ('path', 'repo_path'):
                names.update(VAR.findall(json.dumps(value)))
    path_names = set()
    for key in ('path', 'repo_path'):
        path_names.update(VAR.findall(str(config.get('extra_args', {}).get(key, ''))))
    names.update(set(VAR.findall(json.dumps(config.get('args', [])))) - path_names)
    names.update(VAR.findall(str(config.get('query_prefix', ''))))
    return [str(values[key]) for key in names if values.get(key) and len(str(values[key])) >= 4]


def _redact(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, '[redacted]')
        return value
    if isinstance(value, dict):
        return {_redact(key, secrets): _redact(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item, secrets) for item in value]
    return value


def safe_tool(tool):
    annotations = tool.annotations
    readonly_commit = tool.name in ('get_commit','list_commits','search_commits') and annotations and annotations.read_only_hint is True
    return (not WRITE.search(tool.name) or bool(readonly_commit)) and not (annotations and annotations.read_only_hint is False)


def select_tool(tools, config):
    configured = config.get('search_tool')
    candidates = [t for t in tools if safe_tool(t) and
                  (t.name == configured if configured else re.search(r'search|query|find|list', t.name + ' ' + (t.description or ''), re.I))]
    if not candidates:
        raise ValueError('No safe read-only search tool available')
    return max(candidates, key=lambda t: (
        bool(t.annotations and t.annotations.read_only_hint),
        bool(re.search(r'search|query|find', t.name, re.I)), 'search' in t.name.lower()))


def fill_arguments(tool, query, k, config):
    schema = tool.input_schema
    props = schema.get('properties', {})
    args = copy.deepcopy(config.get('extra_args', {}))
    def has_type(info, kind):
        value = info.get('type')
        return value == kind or (isinstance(value, list) and kind in value) or any(
            has_type(branch, kind) for branch in info.get('anyOf', []) + info.get('oneOf', []))
    strings = [p for p, info in props.items() if has_type(info, 'string')]
    required = schema.get('required', [])
    named = lambda p: bool(re.search(r'query|^q$|text|search|keywords', p, re.I))
    key = config.get('query_arg')
    if key and key not in props:
        raise ValueError('query_arg is not in the tool schema')
    if not key and not ('query_arg' in config and config['query_arg'] is None):
        key = next((p for p in strings if p in required and named(p)), None)
        key = key or next((p for p in strings if named(p)), None)
        key = key or next((p for p in strings if p not in args), None)
    if key:
        args[key] = config.get('query_prefix', '') + query
    for p, info in props.items():
        if p.lower() in ('k', 'limit', 'count', 'max_count', 'max_results', 'per_page', 'perpage', 'pagesize', 'page_size', 'maxcount', 'maxresults', 'max_items', 'maxitems', 'top', 'first') and (has_type(info, 'integer') or has_type(info, 'number')):
            args[p] = min(max(1, k), MAX_ROWS, info.get('maximum', MAX_ROWS))
    return args


def _field(row, path):
    for part in path.split('.'):
        if not isinstance(row, dict):
            return None
        row = row.get(part)
    return row


def _rows(data):
    if isinstance(data, str):
        try:
            parsed = json.loads(data[:MAX_RESULT])
            if isinstance(parsed, (list, dict)):
                return _rows(parsed)
        except ValueError:
            pass
    if isinstance(data, dict) and len(data) == 1 and isinstance(data.get('content'), str):
        return _rows(data['content'])
    if isinstance(data, list):
        return data[:MAX_ROWS]
    if isinstance(data, dict):
        for key in ('items', 'results', 'messages', 'issues', 'matches', 'result', 'data', 'commits', 'files'):
            if isinstance(data.get(key), (dict, list)) or (key == 'result' and isinstance(data.get(key), str)):
                return _rows(data[key])
        return [data]
    return [{'text': part} for part in chunk_text(str(data), 4000)[:MAX_ROWS]]


def map_result(data, config, k):
    if isinstance(data, str):
        data = data[:MAX_RESULT]
        try:
            data = json.loads(data)
        except (ValueError, TypeError):
            pass
    field_map = config.get('field_map', {})
    name = config['name']
    # Include the unique server name even for GitHub/Slack variants.
    prefix = 'GH' if name.lower().startswith('github') else 'SL' if name.lower().startswith('slack') else 'MCP'
    out = []
    for row in _rows(data):
        if not isinstance(row, dict):
            row = {'text': str(row)}
        def get(field, choices):
            if field in field_map:
                return _field(row, field_map[field])
            return next((_field(row, key) for key in choices if _field(row, key) is not None), None)
        body = get('text', ['body', 'text', 'content', 'description', 'message', 'snippet'])
        title = row.get('title', '') if 'text' not in field_map else ''
        text = '\n'.join(str(v) for v in (title, body) if v) or json.dumps(row, ensure_ascii=False)
        url = get('url', ['html_url', 'url', 'permalink', 'web_url'])
        suffix = f'\nSource: {str(url)[:1000]}' if url else ''
        text = text[:4500 - len(suffix)] + suffix
        rawid = str(get('id', (['number', 'id', 'ts', 'key', 'hash', 'url'] if prefix == 'GH' else ['id', 'number', 'ts', 'key', 'hash', 'url'])) or hashlib.sha256(text.encode()).hexdigest()[:16])
        cid = re.sub(r'[^A-Za-z0-9_.:-]', '-', rawid)[:100]
        # Hash prevents sanitized IDs (e.g. URLs) from colliding.
        rid = f'{prefix}-{name}-{cid}-{hashlib.sha256(rawid.encode()).hexdigest()[:8]}'
        date = get('date', ['created_at', 'updated_at', 'ts', 'date'])
        try:
            date = dt.datetime.fromtimestamp(float(date), dt.timezone.utc).date() if re.fullmatch(r'\d{10}(\.\d+)?', str(date)) else dt.date.fromisoformat(str(date)[:10])
        except (ValueError, TypeError, OverflowError, OSError):
            date = None
        author = get('author', ['user', 'author', 'login', 'name'])
        if isinstance(author, dict):
            author = author.get('login') or author.get('name') or author.get('id')
        out.append(Record(id=rid, source=name, text=text, date=date, author=str(author) if author else None, kind='mcp'))
        if len(out) >= min(max(k, 0), MAX_ROWS):
            break
    return out if k > 0 else []


@asynccontextmanager
async def _http(url, headers):
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared._httpx_utils import create_mcp_http_client
    async with create_mcp_http_client(headers=headers) as http:
        async with streamable_http_client(url, http_client=http) as streams:
            yield streams[:2]


class McpAdapter:
    """One persistent client owned by one task, including its transport cancel scopes."""
    def __init__(self, config, timeout=10, server=None):
        self.config = copy.deepcopy(config)
        self.timeout = timeout
        self.server = server
        self.tool = None
        self.tools = []
        self.connected = False
        self.last_error = None
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.queue = asyncio.Queue()
        self.worker = asyncio.run_coroutine_threadsafe(self._worker(), self.loop)

    async def _worker(self):
        stack, client = None, None
        while True:
            action, query, k, future, deadline = await self.queue.get()
            if future.cancelled() or time.monotonic() >= deadline:
                self.last_error = 'MCP request deadline exceeded'
                if not future.done():
                    future.set_result(([], [dict(server=self.config['name'], tool='queue', args={}, rows=0, ms=0, error='MCP request deadline exceeded')]))
                continue
            self.deadline = deadline
            events = []
            if action == 'close':
                if stack:
                    await stack.aclose()
                future.set_result(None)
                return
            try:
                if client is None:
                    cfg = substitute(self.config)
                    stack = AsyncExitStack()
                    target = self.server
                    if target is None and cfg['transport'] == 'stdio':
                        target = StdioServerParameters(command=cfg['command'], args=cfg.get('args', []), env={**base_env(), **cfg.get('env', {})})
                        # Never echo a child server's diagnostics: they may include credentials.
                        from mcp.client.stdio import stdio_client
                        stderr = stack.enter_context(open(os.devnull, 'w'))
                        target = stdio_client(target, errlog=stderr)
                    elif target is None:
                        target = _http(cfg['url'], cfg.get('headers', {}))
                    async with asyncio.timeout(min(self.timeout, max(0, self.deadline - time.monotonic()))):
                        client = await stack.enter_async_context(Client(target, read_timeout_seconds=self.timeout))
                        start = time.monotonic()
                        self.tools = (await client.list_tools()).tools
                        self.tool = select_tool(self.tools, self.config)
                        events.append(self._event('list_tools', {}, len(self.tools), start))
                    self.connected = True
                if action == 'read':
                    data = await self._call(client, query['tool'], query['args'], events)
                    self.last_error = None
                    if not future.done(): future.set_result((data, events))
                    continue
                if self.config.get('adapter') == 'gdrive_file':
                    data = await self._call(client, 'gdrive_read_file', self.config['extra_args'], events)
                    from cse.mcp_selection import readable_drive_text
                    text = readable_drive_text(data)[:MAX_RESULT]
                    fid = self.config['extra_args']['fileId']
                    documents = []
                    for n, chunk in enumerate(chunk_text(text, 3000)):
                        documents.extend(map_result([{'id':f'{fid}:{n}', 'text':chunk, 'url':f'https://drive.google.com/file/d/{fid}/view'}],self.config,1))
                    rows = (BM25Index(documents).search(query,k) or documents[:k]) if documents else []
                elif self.config.get('adapter') == 'filesystem':
                    async with asyncio.timeout(min(self.timeout * 2, max(0, self.deadline - time.monotonic()))):
                        rows = await self._filesystem(client, query, k, events)
                else:
                    args = fill_arguments(self.tool, query, k, self.config)
                    result = await self._call(client, self.tool.name, args, events)
                    rows = map_result(result, self.config, k)
                    if self.tool.name in ('git_log', 'git_show'):
                        repo = self.config.get('extra_args', {}).get('repo_path')
                        if repo:
                            url = Path(substitute(repo)).resolve().as_uri()
                            for record in rows:
                                record.text = record.text[:4400] + '\nSource: ' + url
                self.last_error = None
                if not future.done():
                    future.set_result((rows, events))
            except Exception as exc:
                self.last_error = f'{type(exc).__name__}: MCP source unavailable; check configuration, credentials and tool arguments'
                events.append(dict(server=self.config['name'], tool=self.tool.name if self.tool else 'connect/list_tools', args={}, rows=0, ms=0, error=self.last_error))
                self.connected = False
                if stack:
                    try:
                        await stack.aclose()
                    except Exception:
                        pass
                stack, client = None, None
                if not future.done():
                    future.set_result(([], events))

    def _event(self, tool, args, rows, start, error=None):
        # Redact entire configured argument values that contain placeholders, plus sensitive keys.
        def clean(value, key=''):
            if re.search(r'token|secret|password|authorization|api.?key', key, re.I):
                return '[redacted]'
            if isinstance(value, dict):
                return {k: clean(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [clean(v) for v in value]
            if isinstance(value, str) and VAR.search(value):
                return '[environment reference]'
            return value
        return dict(server=self.config['name'], tool=tool, args=_redact(clean(args), _secret_values(self.config)), rows=rows,
                    ms=round((time.monotonic() - start) * 1000, 2), error=error)

    async def _call(self, client, name, args, events):
        tool = next((t for t in self.tools if t.name == name), None)
        if tool is None or not safe_tool(tool):
            raise ValueError('Unsafe or unavailable MCP tool')
        start = time.monotonic()
        try:
            async with asyncio.timeout(min(self.timeout, max(0, self.deadline - time.monotonic()))):
                result = await client.call_tool(name, substitute(args))
            if result.is_error:
                raise ValueError('MCP tool returned an error')
            data = result.structured_content
            if data is None:
                parts = []
                for content in result.content:
                    text = getattr(content, 'text', None)
                    if text is None:
                        text = getattr(getattr(content, 'resource', None), 'text', None)
                    if isinstance(text, str):
                        parts.append(text[:MAX_RESULT])
                data = '\n'.join(parts)[:MAX_RESULT]
            data = _redact(data, _secret_values(self.config))
            if len(json.dumps(data, default=str)) > MAX_RESULT:
                if isinstance(data, str):
                    data = data[:MAX_RESULT]
                else:
                    data = _rows(data)[:MAX_ROWS]
                    bounded = []
                    size = 0
                    for row in data:
                        # Keep a useful prefix from oversized individual records.
                        if isinstance(row, dict):
                            row = {key: value[:8000] if isinstance(value, str) else value for key, value in row.items()}
                        length = len(json.dumps(row, default=str))
                        if size + length > MAX_RESULT:
                            break
                        bounded.append(row)
                        size += length
                    data = bounded
            events.append(self._event(name, args, len(_rows(data)), start))
            return data
        except Exception:
            events.append(self._event(name, args, 0, start, 'MCP call failed or timed out'))
            raise

    async def _filesystem(self, client, query, k, events):
        root = str(Path(substitute(self.config['extra_args']['path'])).resolve())
        listing = await self._call(client, 'directory_tree', {'path': root}, events)
        for _ in range(4):
            if isinstance(listing, str):
                listing = json.loads(listing)
            elif isinstance(listing, dict):
                listing = listing.get('result', listing.get('tree', listing.get('content', [])))
            else:
                break
        paths = []
        def walk(nodes, parent):
            for node in nodes if isinstance(nodes, list) else []:
                path = str(Path(parent, node.get('name', '')).resolve())
                if not Path(path).is_relative_to(root):
                    continue
                if node.get('type') == 'directory':
                    walk(node.get('children', []), path)
                elif Path(path).suffix.lower() in ('.md', '.txt', '.json', '.csv', '.log', '.rst', '.py', '.ts'):
                    paths.append(path)
        walk(listing, root)
        rows = []
        for path in paths[:40]:
            text = await self._call(client, 'read_text_file', {'path': path, 'head': 200}, events)
            if isinstance(text, dict):
                text = text.get('content', text.get('result', json.dumps(text)))
            for n, chunk in enumerate(chunk_text(str(text)[:20_000], 3000)):
                rows.extend(map_result([{'id': f'{path}:{n}', 'text': chunk, 'url': Path(path).as_uri()}], self.config, 1))
        return BM25Index(rows).search(query, k) if rows else []

    def _request(self, action, query, k, wait_timeout=None):
        wait_timeout = self.timeout * 4 + 1 if wait_timeout is None else wait_timeout
        deadline = time.monotonic() + wait_timeout
        async def submit():
            future = self.loop.create_future()
            await self.queue.put((action, query, k, future, deadline))
            return await future
        # Filesystem retrieval may make several bounded calls; the total is bounded too.
        job = asyncio.run_coroutine_threadsafe(submit(), self.loop)
        try:
            return job.result(wait_timeout)
        except TimeoutError:
            job.cancel()
            self.last_error = 'MCP request deadline exceeded'
            return [], [dict(server=self.config['name'], tool='connect', args={}, rows=0, ms=0, error='MCP request deadline exceeded')]

    def search(self, query, k, wait_timeout=None):
        return self._request('search', query, k, wait_timeout)

    def read(self, tool, args):
        data, events = self._request('read', {'tool':tool,'args':args}, 0)
        if any(event.get('error') for event in events):
            raise ValueError('MCP account listing unavailable. Check connection and account access.')
        return data

    def close(self):
        async def stop():
            future = self.loop.create_future()
            await self.queue.put(('close', '', 0, future, float('inf')))
            await future
        try:
            asyncio.run_coroutine_threadsafe(stop(), self.loop).result(self.timeout * 4 + 3)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(timeout=2)


class McpSourceRegistry:
    def __init__(self, path=None, timeout=10):
        self.path = Path(path if path is not None else os.environ.get('CSE_MCP_SOURCES_FILE', ROOT / 'mcp_sources.json'))
        self.timeout = min(timeout, 10)
        self.lock = threading.RLock()
        self.entries = {}
        self.adapters = {}
        self.records = {}
        self.load()
        from cse.github_repos import RepositoryImports
        self.repositories = RepositoryImports(self)

    def load(self):
        if self.path.exists():
            data = json.loads(self.path.read_text())
            if isinstance(data, dict):
                data = data.get('sources', [])
            for entry in data:
                self.entries[entry['name']] = self.validate(entry)
        return self

    def validate(self, entry):
        if not isinstance(entry, dict):
            raise ValueError('source must be an object')
        entry = {k: copy.deepcopy(v) for k, v in entry.items() if k not in ('variables', 'status', 'connected', 'tool_used', 'last_error', 'selection')}
        if not isinstance(entry.get('name'), str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,59}', entry['name']):
            raise ValueError('name must be a short alphanumeric server name')
        if entry['name'] in ('uploads', 'docs', 'tickets', 'conversations', 'people', 'projects', 'mailing_lists', 'kips', 'ticket_comments'):
            raise ValueError('name conflicts with a dataset source')
        if not isinstance(entry.get('description'), str):
            raise ValueError('description is required')
        if not isinstance(entry.get('enabled', True), bool):
            raise ValueError('enabled must be boolean')
        entry.setdefault('enabled', True)
        if not isinstance(entry.get('query_prefix', ''), str):
            raise ValueError('query_prefix must be a string')
        if entry.get('transport') == 'stdio':
            command = entry.get('command', '')
            if command not in ('npx', 'uvx', 'docker', 'node', 'python') and not (isinstance(command, str) and Path(command).is_absolute() and entry.get('confirmed_absolute_command') is True):
                raise ValueError('command must be npx, uvx, docker, node, python or a confirmed absolute path')
            if not isinstance(entry.get('args', []), list) or not all(isinstance(a, str) for a in entry.get('args', [])):
                raise ValueError('args must be a list of strings')
        elif entry.get('transport') == 'http':
            url = urlsplit(entry.get('url', ''))
            if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password or url.fragment:
                raise ValueError('url must be http(s) without credentials or fragment')
            if url.query:
                pairs = parse_qsl(url.query, keep_blank_values=True)
                options = dict(pairs)
                scoped_supabase = (url.scheme == 'https' and url.hostname == 'mcp.supabase.com' and url.path == '/mcp'
                    and len(options) == len(pairs) and set(options) <= {'project_ref', 'read_only', 'features'}
                    and options.get('read_only') == 'true'
                    and (re.fullmatch(r'[a-z0-9]{20}', options.get('project_ref', '')) or options.get('project_ref') == '${SUPABASE_PROJECT_REF}')
                    and set(options.get('features', 'database').split(',')) <= {'database', 'docs', 'debugging'})
                if not scoped_supabase:
                    raise ValueError('URL query is supported only for project-scoped, read-only Supabase endpoints; credentials belong in headers')
        else:
            raise ValueError('transport must be stdio or http')
        for key in ('env', 'headers', 'extra_args', 'field_map'):
            if not isinstance(entry.get(key, {}), dict):
                raise ValueError(f'{key} must be an object')
        for key in ('env', 'headers'):
            for name, value in entry.get(key, {}).items():
                if not isinstance(value, str):
                    raise ValueError(f'{key} values must be strings')
                if (key == 'headers' or re.search(r'token|secret|password|api.?key', name, re.I)) and not re.fullmatch(r'(?:Bearer )?\$\{[A-Za-z_][A-Za-z0-9_]*\}', value):
                    raise ValueError('Credentials must use ${ENVIRONMENT_VARIABLE} references')
        def check_secrets(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if re.search(r'token|secret|password|authorization|api.?key', key, re.I):
                        if not isinstance(item, str) or not re.fullmatch(r'(?:Bearer )?\$\{[A-Za-z_][A-Za-z0-9_]*\}', item):
                            raise ValueError('Credentials must be environment references')
                    check_secrets(item)
            elif isinstance(value, list):
                for item in value:
                    check_secrets(item)
        check_secrets(entry.get('extra_args', {}))
        if not all(isinstance(v, str) for v in entry.get('field_map', {}).values()):
            raise ValueError('field_map values must be dotted field paths')
        if not isinstance(entry.get('authority_prior', .7), (int, float)) or not 0 <= entry.get('authority_prior', .7) <= 1:
            raise ValueError('authority_prior must be between zero and one')
        if entry.get('adapter') not in (None, 'filesystem', 'github_repository', 'gdrive_file'):
            raise ValueError('unsupported adapter')
        return entry

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(list(self.entries.values()), indent=2) + '\n')
        temp.replace(self.path)

    def add(self, entry):
        entry = self.validate(entry)
        with self.lock:
            old = self.adapters.pop(entry['name'], None)
            if old:
                old.close()
            self.entries[entry['name']] = entry
            self.save()
        return entry

    def remove(self, name):
        with self.lock:
            if name not in self.entries:
                raise ValueError('Unknown MCP source')
            self.repositories.remove(name)
            for rid in [rid for rid, record in self.records.items() if record.source == name]:
                del self.records[rid]
            adapter = self.adapters.pop(name, None)
            if adapter:
                adapter.close()
            del self.entries[name]
            self.save()

    def enable(self, name, enabled=True):
        if name not in self.entries:
            raise ValueError('Unknown MCP source')
        return self.add({**self.entries[name], 'enabled': enabled})

    def bind_server(self, name, server):
        """Bind an embedded MCPServer using the same adapter as external transports."""
        self.adapters[name] = McpAdapter(self.entries[name], self.timeout, server)

    def adapter(self, name):
        with self.lock:
            if name not in self.adapters:
                self.adapters[name] = McpAdapter(self.entries[name], self.timeout)
            return self.adapters[name]

    def list(self):
        values = environment()
        with self.lock:
            out = []
            for name, entry in self.entries.items():
                variables = sorted(set(VAR.findall(json.dumps(entry))))
                missing = [v for v in variables if not values.get(v)]
                adapter = self.adapters.get(name)
                repository = self.repositories.status(name)
                from cse.mcp_selection import selection_for
                selection = selection_for(entry)
                out.append({**entry, 'variables': {v: bool(values.get(v)) for v in variables},
                            'status': 'needs token' if missing else 'disabled' if not entry['enabled'] else 'indexed' if entry.get('adapter') == 'github_repository' and self.repositories.snapshot(name) else 'connected' if adapter and adapter.connected else 'error' if adapter and adapter.last_error else 'ready',
                            'connected': bool(adapter and adapter.connected), 'tool_used': adapter.tool.name if adapter and adapter.tool else None,
                            'last_error': adapter.last_error if adapter else None,
                            'repository': repository or entry.get('repository'), 'selection': selection})
            return out

    def _retrieve(self, name, query, k):
        with self.lock:
            if name not in self.entries:
                raise ValueError('Unknown MCP source')
            cached = self.entries[name].get('adapter') == 'github_repository'
            adapter = None if cached else self.adapter(name)
        if cached:
            start = time.monotonic()
            rows = self.repositories.search(name, query, min(max(k, 0), MAX_ROWS))
            events = [dict(server=name, tool='repository_cache_search', args={'query':query}, rows=len(rows), ms=round((time.monotonic()-start)*1000,2), error=None, cached=True)]
        else:
            rows, events = adapter.search(query, min(max(k, 0), MAX_ROWS))
        trace = TRACE.get()
        if trace:
            for event in events:
                trace.add('repository_search' if event.get('cached') else 'mcp_call', **event)
        with self.lock:
            self.records.update({r.id: r for r in rows})
        return adapter, rows, events

    def search(self, name, query, k):
        return self._retrieve(name, query, k)[1]

    def test(self, name, query='context'):
        adapter, rows, events = self._retrieve(name, query, 3)
        error = next((event['error'] for event in events if event.get('error')), None)
        return dict(ok=error is None, tools=[t.name for t in adapter.tools] if adapter else ['get_file_contents','list_commits'],
                    tool_used=(adapter.tool.name if adapter.tool else None) if adapter else 'repository_cache_search',
                    preview=[r.model_dump(mode='json') for r in rows[:3]], error=error)

    def close(self):
        for adapter in list(self.adapters.values()):
            adapter.close()
        self.adapters.clear()


class McpSourcesConnector:
    def __init__(self, inner, registry):
        self.inner, self.registry = inner, registry
        self.records = ChainMap(registry.records, getattr(inner, 'records', {}))

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def sources(self):
        with self.registry.lock:
            dataset_sources = list(self.inner.sources())
            names = {source.name for source in dataset_sources}
            return dataset_sources + [Source(name=e['name'], description=e['description'],
                    record_types=['mcp'], authority_prior=e.get('authority_prior', .7))
                    for e in self.registry.entries.values() if e['enabled'] and e['name'] not in names]

    def search(self, source, query, k):
        if source in {s.name for s in self.inner.sources()}:
            return self.inner.search(source, query, k)
        with self.registry.lock:
            entry = self.registry.entries.get(source)
        if entry:
            if not entry['enabled']:
                return []
            try:
                return self.registry.search(source, query, k)
            except ValueError:
                return []
        return self.inner.search(source, query, k)


def presets():
    entries = json.loads((ROOT / 'mcp_sources.example.json').read_text())
    values = environment()
    return [{**e, 'variables': {v: bool(values.get(v)) for v in sorted(set(VAR.findall(json.dumps(e))))}} for e in entries]
