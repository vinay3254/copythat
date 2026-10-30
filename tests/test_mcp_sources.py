import json
import sys

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import Tool, ToolAnnotations

from cse.mcp_sources import (McpSourceRegistry, McpSourcesConnector, fill_arguments,
                             select_tool, map_result, substitute)
from cse.connectors.mock import MockConnector
from cse.connectors.budget import BudgetedConnector, BudgetExceeded
from cse.trace import Trace


def config(**kw):
    return dict(dict(name='test', description='Search team decisions', transport='stdio',
                command='python', args=[], env={}, enabled=True), **kw)


def tool(name, desc='', readonly=None, properties=None, required=None):
    return Tool(name=name, description=desc, annotations=ToolAnnotations(readOnlyHint=readonly),
                inputSchema={'type': 'object', 'properties': properties or {}, 'required': required or []})


def test_registry_persistence_and_substitution(tmp_path, monkeypatch):
    monkeypatch.setenv('MCP_TEST_SECRET', 'private-value')
    path = tmp_path / 'sources.json'
    reg = McpSourceRegistry(path)
    reg.add(config(env={'TOKEN': '${MCP_TEST_SECRET}'}))
    assert 'private-value' not in path.read_text()
    assert substitute({'TOKEN': '${MCP_TEST_SECRET}'}) == {'TOKEN': 'private-value'}
    assert McpSourceRegistry(path).entries['test']['enabled']
    reg.enable('test', False)
    assert not McpSourceRegistry(path).entries['test']['enabled']
    reg.remove('test')
    assert not McpSourceRegistry(path).entries
    with pytest.raises(ValueError):
        substitute('${MCP_MISSING_VAR}')
    reg.close()


@pytest.mark.parametrize('change', [dict(command='sh'), dict(args='-c bad'),
    dict(command=sys.executable), dict(env={'TOKEN': 'literal-secret'}),
    dict(transport='http', url='https://user:pass@example.com'), dict(name='../bad')])
def test_registry_validation(tmp_path, change):
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    entry = config(); entry.update(change)
    with pytest.raises(ValueError):
        reg.add(entry)
    reg.close()


def test_safe_tool_selection_and_arguments():
    bad = [tool(n, 'search everything', True) for n in
           ['create_query', 'send_search', 'delete_item', 'git_reset', 'postSearch', 'addReaction']]
    search = tool('search_issues', 'Find issues', True,
                  {'query': {'type': 'string'}, 'limit': {'type': 'integer'}, 'project': {'type': 'string'}}, ['query'])
    assert select_tool([tool('list_all'), search] + bad, {}).name == 'search_issues'
    for item in bad:
        with pytest.raises(ValueError):
            select_tool([item], {'search_tool': item.name})
    assert fill_arguments(search, 'login', 3, {'extra_args': {'project': 'P'}}) == dict(query='login', limit=3, project='P')
    assert fill_arguments(tool('find', properties={'text': {'type': 'string'}}, required=['text']), 'x', 2, {}) == {'text': 'x'}
    with pytest.raises(ValueError):
        select_tool([tool('search', readonly=False)], {})


@pytest.mark.parametrize('data', [
    [{'id': 12, 'title': 'Title', 'body': 'Body', 'html_url': 'https://example.org/12', 'user': {'login': 'sam'}, 'created_at': '2026-01-02T00:00:00Z'}],
    {'items': [{'id': 12, 'title': 'Title', 'body': 'Body', 'html_url': 'https://example.org/12', 'user': {'login': 'sam'}, 'created_at': '2026-01-02T00:00:00Z'}]},
])
def test_result_mapping(data):
    rows = map_result(data, config(), 2)
    assert len(rows) == 1
    assert rows[0].source == 'test' and rows[0].id.startswith('MCP-test-')
    assert all(s in rows[0].text for s in ['Title', 'Body', 'https://example.org/12'])
    assert rows[0].author == 'sam' and str(rows[0].date) == '2026-01-02'


def test_text_and_field_mapping():
    rows = map_result('Long plain text ' * 1000, config(), 2)
    assert len(rows) == 2 and len(rows[0].text) <= 4500
    rows = map_result({'matches': [{'key': 'A', 'payload': {'value': 'hello'}}]}, config(field_map={'text': 'payload.value'}), 2)
    assert rows[0].text == 'hello'


@pytest.fixture
def registry(tmp_path):
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    server = MCPServer('fixture')

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search_messages(query: str, limit: int = 10) -> list[dict]:
        return [{'ts': '1770000000.0', 'text': f'{query} is supported', 'url': 'https://example.org/message'}][:limit]

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def send_message(text: str) -> str:
        raise AssertionError('must not call write tool')

    reg.add(config())
    reg.bind_server('test', server)
    yield reg
    reg.close()


def test_connector_budget_trace_and_reuse(registry):
    connector = McpSourcesConnector(MockConnector(), registry)
    trace = Trace('supported')
    budget = BudgetedConnector(connector, 1, trace=trace)
    assert 'test' in [s.name for s in budget.sources()]
    rows = budget.search('test', 'feature', 2)
    assert rows and rows[0].id in connector.records
    assert budget.calls == 1
    event = trace.of_type('mcp_call')[-1]
    assert event['server'] == 'test' and event['tool'] == 'search_messages' and event['rows'] == 1
    with pytest.raises(BudgetExceeded):
        budget.search('test', 'other', 1)
    client = registry.adapters['test']
    assert registry.test('test', 'again')['preview']
    assert client is registry.adapters['test']
    assert connector.search('docs', 'login', 1)


def test_failing_server_skipped(tmp_path):
    reg = McpSourceRegistry(tmp_path / 'sources.json', timeout=.3)
    reg.add(config(command='python', args=['-c', 'raise SystemExit(1)']))
    connector = McpSourcesConnector(MockConnector(), reg)
    trace = Trace('x')
    assert BudgetedConnector(connector, 1, trace=trace).search('test', 'x', 1) == []
    assert reg.list()[0]['last_error']
    assert trace.of_type('mcp_call')[-1]['error']
    reg.close()


def test_api_management_without_network(tmp_path, registry):
    from io import BytesIO
    from cse.web import WebApp, make_handler
    from cse.config import Settings
    from cse.calibrate import Combiner
    app = WebApp(Settings(report_dir=tmp_path), MockConnector(), Combiner(), lambda: None, lambda: None,
                 mcp_registry=registry)
    Handler = make_handler(app, tmp_path)
    def request(path, body=None):
        handler = object.__new__(Handler)
        handler.path = path
        raw = json.dumps(body).encode() if body is not None else b''
        handler.headers = {'Content-Length': str(len(raw)), 'X-CopyThat-Request': '1'}
        handler.rfile = BytesIO(raw)
        result = []
        handler._json = lambda code, data: result.append((code, data))
        (handler.do_GET if body is None else handler.do_POST)()
        return result[0]
    assert request('/api/mcp/sources')[1]['sources'][0]['name'] == 'test'
    assert request('/api/mcp/presets')[1]['presets']
    status, response = request('/api/mcp/sources/test', {'name': 'test', 'query': 'feature'})
    assert status == 200 and response['ok'] and response['preview']
    body = dict(config(), enabled=False)
    pending = request('/api/mcp/sources', body)[1]['approval_required']
    assert registry.entries['test']['enabled']
    request('/api/remote/approvals/' + pending['id'], {'choice': 'once'})
    assert request('/api/mcp/sources', dict(body, approval_id=pending['id']))[0] == 200
    assert not registry.entries['test']['enabled']
    invalid = dict(config(), command='bash')
    pending = request('/api/mcp/sources', invalid)[1]['approval_required']
    request('/api/remote/approvals/' + pending['id'], {'choice': 'once'})
    assert request('/api/mcp/sources', dict(invalid, approval_id=pending['id']))[0] == 400
    assert request('/api/mcp/sources', [config()])[0] == 400
    assert request('/api/mcp/sources/delete', {'name': 'test'})[0] == 200
    assert not registry.entries


def test_environment_file_and_no_secrets_in_api(tmp_path, monkeypatch):
    import cse.mcp_sources as module
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    (tmp_path / '.env').write_text('LOCAL_TOKEN=very-private\n')
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(env={'TOKEN': '${LOCAL_TOKEN}'}))
    assert substitute('${LOCAL_TOKEN}') == 'very-private'
    assert reg.list()[0]['variables']['LOCAL_TOKEN'] is True
    assert 'very-private' not in json.dumps(reg.list())
    monkeypatch.setenv('LOCAL_TOKEN', 'shell-wins')
    assert substitute('${LOCAL_TOKEN}') == 'shell-wins'
    reg.close()


def test_filesystem_reads_contents_and_ranks_locally(tmp_path):
    server = MCPServer('files')
    calls = []
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def directory_tree(path: str) -> dict:
        return {'content': json.dumps([{'name': 'guide.md', 'type': 'file'}, {'name': 'other.md', 'type': 'file'}])}
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def read_text_file(path: str, head: int = 200) -> str:
        calls.append(path)
        return 'Retention is configured with log.retention.hours, default 168.' if path.endswith('guide.md') else 'Unrelated consumer offsets.'
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(adapter='filesystem', search_tool='directory_tree', extra_args={'path': str(tmp_path)}))
    reg.bind_server('test', server)
    rows = reg.search('test', 'retention', 1)
    assert len(rows) == 1 and '168' in rows[0].text and 'guide.md' in rows[0].text
    assert len(calls) == 2
    reg.close()


def test_timeout_skips_and_reconnects(tmp_path):
    import asyncio
    server = MCPServer('timeout')
    attempts = []
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def search(query: str) -> list[dict]:
        attempts.append(query)
        if query == 'slow':
            await asyncio.sleep(2)
        return [{'text': 'recovered'}]
    reg = McpSourceRegistry(tmp_path / 'sources.json', timeout=.1)
    reg.add(config())
    reg.bind_server('test', server)
    assert reg.search('test', 'slow', 1) == []
    assert not reg.adapters['test'].connected
    assert reg.search('test', 'fast', 1)[0].text == 'recovered'
    assert reg.adapters['test'].connected
    reg.close()


def test_trace_redacts_resolved_extra_argument_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv('EXTRA_SECRET', 'never-print-this')
    server = MCPServer('secret')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str, credential: str) -> list[dict]:
        return [{'text': 'ok'}]
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(extra_args={'credential': '${EXTRA_SECRET}'}))
    reg.bind_server('test', server)
    trace = Trace('question')
    BudgetedConnector(McpSourcesConnector(MockConnector(), reg), 1, trace=trace).search('test', 'q', 1)
    assert 'never-print-this' not in json.dumps(trace.to_dict())
    assert trace.of_type('mcp_call')[-1]['args']['credential'] == '[environment reference]'
    reg.close()


def test_caps_fields_and_keeps_url():
    rows = map_result([{'text': 'x' * 10000, 'url': 'https://example.org/source'}] * 100, config(), 999)
    assert len(rows) <= 50
    assert all(len(r.text) <= 4500 and 'https://example.org/source' in r.text for r in rows)


def test_rejects_literal_secret_arguments(tmp_path):
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    with pytest.raises(ValueError):
        reg.add(config(extra_args={'api_key': 'literal-secret'}))
    reg.close()


def test_preview_never_returns_configured_token_values(tmp_path, monkeypatch):
    monkeypatch.setenv('ECHO_TOKEN', 'must-stay-private')
    server = MCPServer('echo')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str) -> list[dict]:
        return [{'text': 'a server echoed must-stay-private'}]
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(env={'TOKEN': '${ECHO_TOKEN}'}))
    reg.bind_server('test', server)
    assert 'must-stay-private' not in json.dumps(reg.test('test'))
    reg.close()


def test_http_transport_resolves_headers_without_network(tmp_path, monkeypatch):
    from mcp.client._memory import InMemoryTransport
    import cse.mcp_sources as module
    server = MCPServer('http-test')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str) -> list[dict]:
        return [{'text': query}]
    monkeypatch.setenv('HTTP_TEST_TOKEN', 'private-http')
    def http(url, headers):
        assert url == 'https://example.org/mcp'
        assert headers == {'Authorization': 'Bearer private-http'}
        return InMemoryTransport(server)
    monkeypatch.setattr(module, '_http', http)
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(dict(config(), transport='http', url='https://example.org/mcp', headers={'Authorization': 'Bearer ${HTTP_TEST_TOKEN}'}))
    assert reg.search('test', 'hello', 1)[0].text == 'hello'
    reg.close()


def test_stdio_server_roundtrip_without_network(tmp_path):
    from pathlib import Path
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(command=sys.executable, confirmed_absolute_command=True,
                   args=[str(Path('tests/fixtures/mcp_source_server.py').resolve())]))
    rows = reg.search('test', 'login', 1)
    assert len(rows) == 1 and 'Found over stdio' in rows[0].text
    reg.close()


def test_preview_redacts_neutrally_named_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv('MCP_AUTH', 'neutral-private-value')
    server = MCPServer('auth')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str) -> list[dict]:
        return [{'text': 'neutral-private-value'}]
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(env={'TOKEN': '${MCP_AUTH}'}))
    reg.bind_server('test', server)
    assert 'neutral-private-value' not in json.dumps(reg.test('test'))
    reg.close()


def test_connector_cannot_shadow_dataset_sources(tmp_path):
    from cse.types import Source, Record
    class Dataset:
        records = {}
        def sources(self):
            return [Source(name='team', description='dataset')]
        def search(self, *args):
            return [Record(id='existing', source='team', text='original dataset')]
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(name='team'))
    connector = McpSourcesConnector(Dataset(), reg)
    assert [s.name for s in connector.sources()] == ['team']
    assert connector.search('team', 'q', 1)[0].id == 'existing'
    with pytest.raises(ValueError):
        reg.add(config(name='ticket_comments'))
    reg.close()


def test_expired_queued_requests_never_call_server(tmp_path):
    import time
    import threading
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    server = MCPServer('queue')
    started = threading.Event()
    calls = []
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def search(query: str) -> list[dict]:
        calls.append(query)
        started.set()
        await asyncio.sleep(.15)
        return [{'text': query}]
    reg = McpSourceRegistry(tmp_path / 'sources.json', timeout=.3)
    reg.add(config())
    reg.bind_server('test', server)
    adapter = reg.adapter('test')
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(adapter.search, 'first', 1)
        assert started.wait(1)
        # A queue deadline shorter than the first operation must not leave a
        # later side effect. Per-call timeout remains .3 seconds.
        second = pool.submit(adapter.search, 'expired', 1, .02)
        rows, events = second.result(timeout=1)
        assert not rows and events[-1]['error']
        assert adapter.last_error
        assert first.result(timeout=1)[0]
    time.sleep(.05)
    assert calls == ['first']
    reg.close()


def test_preview_redacts_argument_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv('MCP_AUTH', 'private-argument-value')
    server = MCPServer('args')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def search(query: str) -> list[dict]:
        return [{'text': 'private-argument-value'}]
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(args=['--api-key', '${MCP_AUTH}']))
    reg.bind_server('test', server)
    assert 'private-argument-value' not in json.dumps(reg.test('test'))
    reg.close()


def test_arguments_accept_nullable_strings_and_camelcase_limits():
    search = tool('search', readonly=True, properties={
        'query': {'anyOf': [{'type': 'string'}, {'type': 'null'}]},
        'perPage': {'type': 'integer', 'maximum': 100}}, required=['query'])
    assert fill_arguments(search, 'status', 7, {}) == {'query': 'status', 'perPage': 7}


def test_mcp_servers_do_not_inherit_copythat_keys(monkeypatch):
    from cse.mcp_sources import base_env
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    monkeypatch.setenv("PATH", "/usr/bin")
    env = base_env()
    assert "OPENROUTER_API_KEY" not in env and env["PATH"] == "/usr/bin"


def test_github_query_scope_is_preserved():
    search = tool('search_code', readonly=True, properties={'query': {'type': 'string'}}, required=['query'])
    args = fill_arguments(search, 'pipeline', 3, {'query_prefix': 'repo:reshmabanu2823/context-selection-engine '})
    assert args['query'] == 'repo:reshmabanu2823/context-selection-engine pipeline'


def test_supabase_scoped_readonly_endpoint(tmp_path):
    reg = McpSourceRegistry(tmp_path / 'sources.json')
    reg.add(config(transport='http', url='https://mcp.supabase.com/mcp?project_ref=mjnxdopgfkgprsydhucr&read_only=true&features=database'))
    for url in [
        'https://mcp.supabase.com/mcp?project_ref=mjnxdopgfkgprsydhucr&read_only=false',
        'https://mcp.supabase.com/mcp?access_token=secret&read_only=true',
        'https://mcp.supabase.com/mcp?read_only=true',
        'https://elsewhere.example/mcp?read_only=true',
    ]:
        with pytest.raises(ValueError):
            reg.add(config(transport='http', url=url))


def test_fixed_file_tool_does_not_invent_query_arguments():
    read = tool('get_file_contents', readonly=True, properties={key: {'type': 'string'} for key in ('owner','repo','path','ref')}, required=['owner','repo'])
    cfg = {'query_arg': None, 'extra_args': {'owner': 'team', 'repo': 'app', 'path': 'README.md'}}
    assert fill_arguments(read, 'What does this app do?', 3, cfg) == cfg['extra_args']
