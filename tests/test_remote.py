"""Remote control tests use isolated storage, fake clocks and fake model clients."""
import json
import os
import queue
import threading
import time
import http.client
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from cse.remote.pairing import Pairing, ALPHABET, TTL
from cse.remote.sessions import Sessions, frame
from cse.remote.approvals import Approvals
from cse.remote.http import validate_query
from cse.web import WebApp, make_handler
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.calibrate import Combiner
from cse.heuristic import HeuristicDecider
from cse.llm import FakeLLM


@pytest.fixture
def clock():
    now = [10000.0]
    return now, lambda: now[0]


def pair(store, ip='phone'):
    request, proof = store.request(store.link(), ip, 'iPhone Mobile')
    store.decide(request['id'], request['code'], True)
    _, token = store.claim(request['id'], proof)
    return store.authenticate(token), token


def test_pair_approve_hash_only_restart_permissions(tmp_path, clock):
    now, timer = clock
    store = Pairing(tmp_path / 'remote', clock=timer)
    request, proof = store.request(store.link(), 'phone', 'Android')
    assert len(request['code']) == 8 and set(request['code']) <= set(ALPHABET)
    assert store.claim(request['id'], proof)[0]['status'] == 'pending'
    store.decide(request['id'], request['code'], True)
    result, token = store.claim(request['id'], proof)
    assert result['status'] == 'paired'
    assert store.authenticate(token)
    with pytest.raises(ValueError):
        store.claim(request['id'], proof)
    stored = (tmp_path / 'remote/devices.json').read_text()
    assert token not in stored and proof not in stored and request['code'] not in stored
    assert 'hash' not in str(store.devices())
    if os.name != 'nt':
        assert (tmp_path / 'remote/devices.json').stat().st_mode & 0o777 == 0o600
    assert Pairing(tmp_path / 'remote', clock=timer).authenticate(token)
    assert not Pairing(tmp_path / 'remote', clock=timer).pending


def test_pair_deny_expire_and_proof(tmp_path, clock):
    now, timer = clock
    store = Pairing(tmp_path, clock=timer)
    r, p = store.request(store.link(), 'one', '')
    with pytest.raises(ValueError):
        store.claim(r['id'], 'wrong')
    store.decide(r['id'], r['code'], False)
    assert store.claim(r['id'], p) == ({'status': 'denied'}, None)
    now[0] += TTL + 1
    with pytest.raises(ValueError):
        store.claim(r['id'], p)
    link = store.link()
    now[0] += TTL + 1
    with pytest.raises(ValueError):
        store.request(link, 'new', '')


def test_pair_rate_limit_max_pending_and_lockout(tmp_path, clock):
    now, timer = clock
    store = Pairing(tmp_path, clock=timer)
    r, proof = store.request(store.link(), 'one', '')
    with pytest.raises(ValueError):
        store.request(store.link(), 'one', '')
    for ip in ('two', 'three'):
        store.request(store.link(), ip, '')
    with pytest.raises(ValueError):
        store.request(store.link(), 'four', '')
    for _ in range(5):
        with pytest.raises(ValueError):
            store.decide(r['id'], 'AAAAAAAA' if r['code'] != 'AAAAAAAA' else 'BBBBBBBB', True)
    with pytest.raises(ValueError):
        store.decide(r['id'], r['code'], True)
    with pytest.raises(ValueError):
        store.request(store.link(), 'other', '')
    assert store.state['locked_until'] > now[0]
    now[0] += 3601
    pair(store, 'fresh')


def test_device_rename_mute_and_revoke(tmp_path):
    store = Pairing(tmp_path)
    did, token = pair(store)
    store.update(did, {'name': 'My phone', 'mute': True})
    assert store.devices()[0]['name'] == 'My phone'
    assert store.devices()[0]['mute']
    store.revoke(did)
    assert not store.authenticate(token) and not store.active(did)
    assert not Pairing(tmp_path).authenticate(token)


def test_approval_allow_deny_expire_binding_single_use_audit(tmp_path, clock):
    now, timer = clock
    events = []
    a = Approvals(tmp_path, lambda *e: events.append(e), timer)
    p = a.require('delete_upload', 'binding', 'phone')
    assert p['choices'] == ['once', 'deny'] and 'binding' not in p
    a.decide(p['id'], 'once', 'laptop')
    with pytest.raises(PermissionError):
        a.require('delete_upload', 'different', 'phone', p['id'])
    with pytest.raises(PermissionError):
        a.require('delete_upload', 'binding', 'other', p['id'])
    assert a.require('delete_upload', 'binding', 'phone', p['id']) is None
    with pytest.raises(PermissionError):
        a.require('delete_upload', 'binding', 'phone', p['id'])
    for choice in ('deny', 'expire', 'once_expire'):
        p = a.require('delete_upload', 'binding', 'phone')
        if choice == 'deny':
            a.decide(p['id'], 'deny', 'phone')
        elif choice == 'once_expire':
            a.decide(p['id'], 'once', 'phone')
        now[0] += 301
        with pytest.raises(PermissionError):
            a.require('delete_upload', 'binding', 'phone', p['id'])
    assert any(e[0] == 'notification' for e in events)
    if os.name != 'nt':
        assert (tmp_path / 'audit.jsonl').stat().st_mode & 0o777 == 0o600
    audit = (tmp_path / 'audit.jsonl').read_text()
    assert 'binding' not in audit and 'expired' in audit


def test_mcp_approval_final_laptop(tmp_path):
    a = Approvals(tmp_path)
    p = a.require('mcp', 'binding', 'laptop', local_only=True)
    with pytest.raises(PermissionError):
        a.decide(p['id'], 'once', 'phone')
    a.decide(p['id'], 'once', 'laptop')


def wait_until(fn):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if fn():
            return
        time.sleep(.005)
    assert fn()


def test_session_two_devices_queue_cancel_sync_restart(tmp_path):
    s = Sessions(tmp_path)
    sid = s.create()['id']
    phone = s.subscribe(sid, 'phone', None)
    laptop = s.subscribe(sid, 'laptop', None)
    started, release = threading.Event(), threading.Event()
    calls = []
    def run(body, progress):
        calls.append(body['question'])
        if body['question'] == 'one':
            started.set()
            assert release.wait(2)
        progress('answer_delta', {'system': 'engine', 'text': body['question']})
        return {'answer': body['question']}
    s.submit(sid, {'question': 'one'}, 'phone', run)
    assert started.wait(1)
    s.submit(sid, {'question': 'two'}, 'laptop', run)
    assert [m['status'] for m in s.snapshot(sid)['messages']] == ['running', 'queued']
    s.stop(sid)
    release.set()
    wait_until(lambda: sid not in s.running)
    assert calls == ['one', 'two']
    snap = s.snapshot(sid)
    assert [m['status'] for m in snap['messages']] == ['cancelled', 'done']
    assert snap['messages'][1]['answer'] == {'answer': 'two'}
    assert Sessions(tmp_path).snapshot(sid) == snap
    def drain(q):
        events = []
        while not q.empty():
            events.append(q.get_nowait())
        return events
    assert drain(phone)[-4:] == drain(laptop)[-4:]
    assert any(e['event'] == 'notification' for e in s.data[sid]['events'])
    assert s.snapshot(sid)['messages'][0]['device'] == 'phone'


def test_sse_replay_atomic_snapshot_limit_overflow_and_revocation(tmp_path):
    s = Sessions(tmp_path)
    sid = s.create()['id']
    e = s.emit(sid, 'answer_delta', {'text': 'café\nnext'})
    q = s.subscribe(sid, 'phone', e['id'] - 1)
    assert q.get()['id'] == e['id']
    assert b'event: answer_delta\n' in frame(e)
    assert b'\\nnext' in frame(e)
    assert frame(e).endswith(b'\n\n')
    for _ in range(2):
        s.subscribe(sid, 'phone', None)
    with pytest.raises(ValueError):
        s.subscribe(sid, 'phone', None)
    for i in range(310):
        s.emit(sid, 'stage', {'index': i})
    assert q.qsize() <= 300
    late = s.subscribe(sid, 'late', 0)
    assert late.get()['event'] == 'snapshot'
    s.broadcast('device', {'kind': 'revoked', 'device_id': 'phone'})
    assert q.get_nowait() is None
    s.unsubscribe(sid, q)


@pytest.fixture
def remote_server(tmp_path):
    app = WebApp(Settings(report_dir=tmp_path, trace_dir=tmp_path / 'traces', dataset='mock'), MockConnector(), Combiner(), HeuristicDecider, lambda: FakeLLM(lambda *args: 'Answer'))
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(app, tmp_path))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    def request(path, body=None, token=None, remote=False, headers=None, raw=None):
        conn = http.client.HTTPConnection('127.0.0.1', httpd.server_port, timeout=3)
        h = {'X-CopyThat-Request': '1', **({'X-Forwarded-For': 'phone'} if remote else {}), **({'Cookie': 'cse_device=' + token} if token else {}), **(headers or {})}
        payload = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        conn.request('POST' if payload is not None else 'GET', path, payload, h)
        r = conn.getresponse()
        data = r.read()
        result = (r.status, json.loads(data), dict(r.getheaders()))
        conn.close()
        return result
    yield app, httpd, request
    httpd.shutdown()
    httpd.server_close()


def test_http_pair_full_flow_cookie_only_laptop_and_revocation(remote_server):
    app, server, req = remote_server
    link = app.pairing.link()
    status, p, headers = req('/api/remote/pair/request', {'link': link}, remote=True, headers={'X-Forwarded-Proto': 'https'})
    assert status == 200
    proof = headers['Set-Cookie'].split(';')[0]
    assert 'HttpOnly' in headers['Set-Cookie'] and 'SameSite=Strict' in headers['Set-Cookie'] and 'Secure' in headers['Set-Cookie']
    assert req('/api/sessions', remote=True)[0] == 401
    assert req('/api/remote/pair/decide', {'id': p['id'], 'code': p['code'], 'allow': True}, remote=True)[0] == 401
    pending = req('/api/remote/pair/pending')[1]['pending']
    assert pending[0]['code'] == p['code']
    assert req('/api/remote/pair/decide', {'id': p['id'], 'code': p['code'], 'allow': True})[0] == 200
    status, result, hdr = req('/api/remote/pair/claim', {'id': p['id']}, remote=True, headers={'Cookie': proof, 'X-Forwarded-Proto': 'https'})
    token = hdr['Set-Cookie'].split(';')[0].split('=', 1)[1]
    assert status == 200 and result == {'status': 'paired'}
    assert token not in json.dumps(result) and 'Secure' in hdr['Set-Cookie']
    did = app.pairing.authenticate(token)
    assert req('/api/sessions', remote=True, token=token)[0] == 200
    for path in ('/api/network', '/api/remote/pair/pending', '/api/remote/devices'):
        assert req(path, remote=True, token=token)[0] == 403
    assert req('/api/mcp/sources', {'name': 'evil', 'enabled': True}, remote=True, token=token)[0] == 403
    assert req('/api/remote/revoke', {'id': did})[0] == 202
    app.pairing.revoke(did)
    assert req('/api/sessions', remote=True, token=token)[0] == 401


def test_http_csrf_script_key_and_no_query_cookie_fallback(remote_server):
    app, _, req = remote_server
    assert req('/api/sessions', {}, headers={'X-CopyThat-Request': ''})[0] == 403
    app.access_key = 'script-test-value'
    assert req('/api/sessions', remote=True, headers={'X-CopyThat-Key': app.access_key})[0] == 200
    assert req('/api/sessions?key=' + app.access_key, remote=True)[0] == 401
    assert req('/api/sessions', remote=True, headers={'Cookie': 'cse_key=' + app.access_key})[0] == 401
    app.access_key = None
    assert req('/api/sessions', remote=True, headers={'X-CopyThat-Key': 'script-test-value'})[0] == 401


def test_http_sessions_two_devices_and_approval_execution(remote_server):
    app, _, req = remote_server
    did1, token1 = pair(app.pairing, 'one')
    did2, token2 = pair(app.pairing, 'two')
    sid = req('/api/sessions', {}, token1, True)[1]['id']
    app.ask = lambda question, *args, **kwargs: {'answer': question}
    assert req('/api/sessions/' + sid + '/ask', {'question': 'hello'}, token2, True)[0] == 202
    wait_until(lambda: sid not in app.sessions.running)
    assert req('/api/sessions/' + sid, token=token1, remote=True)[1]['messages'][0]['answer'] == {'answer': 'hello'}
    assert req('/api/sessions/' + sid, token=token2, remote=True)[1]['messages'][0]['device'] == did2
    app.uploads.add('delete.txt', b'delete me')
    pending = req('/api/uploads/delete', {'name': 'delete.txt'}, token1, True)[1]['approval_required']
    assert app.uploads.files()
    assert req('/api/remote/approvals/' + pending['id'], {'choice': 'once'}, token2, True)[0] == 200
    assert req('/api/uploads/delete', {'name': 'delete.txt', 'approval_id': pending['id']}, token1, True)[0] == 200
    assert not app.uploads.files()
    assert req('/api/uploads/delete', {'name': 'delete.txt', 'approval_id': pending['id']}, token1, True)[0] == 403


@pytest.mark.parametrize('body', [[], {'question': 1}, {'question': 'x' * 4001}, {'question': 'q', 'budget': True}, {'question': 'q', 'budget': []}, {'question': 'q', 'mode': []}, {'question': 'q', 'compare': {}}, {'question': 'q', 'dataset': 'oops'}, {'question': 'q', 'adaptive': 'true'}])
def test_input_validation(remote_server, body):
    _, _, req = remote_server
    sid = req('/api/sessions', {})[1]['id']
    assert req('/api/sessions/' + sid + '/ask', body)[0] == 400


def test_http_body_limits_and_unknown_ids(remote_server):
    _, _, req = remote_server
    assert req('/api/sessions', raw=b'{' + b' ' * 65000)[0] == 400
    assert req('/api/sessions', raw=b'[' * 2000 + b'0' + b']' * 2000)[0] == 400
    assert req('/api/sessions/does-not-exist')[0] == 404
    assert req('/api/remote/device', {'mute': 'yes'})[0] in (400, 404)
    assert req('/api/sessions', headers={'Host': 'attacker.example'})[0] == 403


def test_network_qr_never_contains_long_term_key(remote_server):
    app, _, req = remote_server
    app.access_key = 'secret-script-value'
    out = req('/api/network')[1]
    assert '#pair=' in out['active_url']
    assert app.access_key not in json.dumps(out)


def test_http_sse_frames_reconnect_and_immediate_revoke(remote_server):
    app, server, req = remote_server
    did, token = pair(app.pairing)
    sid = app.sessions.create()['id']
    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    conn.request('GET', '/api/sessions/' + sid + '/events', headers={'Cookie': 'cse_device=' + token, 'X-Forwarded-For': 'phone'})
    response = conn.getresponse()
    assert response.status == 200 and response.getheader('X-Accel-Buffering') == 'no'
    def read_frame(r):
        lines = []
        while True:
            line = r.readline()
            if line in (b'\n', b''):
                return b''.join(lines)
            lines.append(line)
    initial = read_frame(response)
    assert b'event: snapshot' in initial
    read_frame(response)  # presence
    read_frame(response)  # device connected
    event = app.sessions.emit(sid, 'answer_delta', {'text': 'one'})
    assert b'one' in read_frame(response)
    conn.close()
    later = app.sessions.emit(sid, 'answer_delta', {'text': 'two'})
    replay_conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
    replay_conn.request('GET', '/api/sessions/' + sid + '/events', headers={'Cookie': 'cse_device=' + token, 'X-Forwarded-For': 'phone', 'Last-Event-ID': str(event['id'])})
    replay = replay_conn.getresponse()
    assert b'event: answer_delta' in read_frame(replay)
    read_frame(replay)  # presence
    app.pairing.revoke(did)
    remaining = replay.read()
    assert b'answer_delta' not in remaining
    replay_conn.close()
    assert req('/api/sessions', token=token, remote=True)[0] == 401


def test_large_upload_approval_binds_exact_content(remote_server):
    app, _, req = remote_server
    calls = []
    app.uploads.add = lambda name, data, **kwargs: calls.append((name, len(data))) or 1
    data = b'a' * (10 * 1024 * 1024 + 1)
    status, pending, _ = req('/api/upload?name=large.txt', raw=data)
    assert status == 202 and not calls
    aid = pending['approval_required']['id']
    assert req('/api/remote/approvals/' + aid, {'choice': 'once'})[0] == 200
    assert req('/api/upload?name=large.txt', raw=b'b' + data[1:], headers={'X-CopyThat-Approval': aid})[0] == 403
    assert not calls
    assert req('/api/upload?name=large.txt', raw=data, headers={'X-CopyThat-Approval': aid})[0] == 200
    assert calls == [('large.txt', len(data))]


def test_tunnel_and_last_revoke_require_confirmation(remote_server, monkeypatch):
    app, _, req = remote_server
    calls = []
    class Tunnel:
        def __init__(self, port): pass
        def start(self):
            calls.append('start')
            return 'https://fake-tunnel.example'
    monkeypatch.setattr('cse.tunnel.CloudflareTunnel', Tunnel)
    did, token = pair(app.pairing)
    aid = req('/api/remote/tunnel', {}, token, True)[1]['approval_required']['id']
    assert not calls
    assert req('/api/remote/approvals/' + aid, {'choice': 'once'}, token, True)[0] == 200
    assert req('/api/remote/tunnel', {'approval_id': aid}, token, True)[0] == 200
    assert calls == ['start']
    aid = req('/api/remote/revoke', {'id': did})[1]['approval_required']['id']
    assert app.pairing.authenticate(token)
    assert req('/api/remote/approvals/' + aid, {'choice': 'once'}, token, True)[0] == 200
    assert req('/api/remote/revoke', {'id': did, 'approval_id': aid})[0] == 200
    assert not app.pairing.authenticate(token)


def test_restart_marks_interrupted_and_dataset_shares_stores(remote_server):
    app, _, _ = remote_server
    child = app.for_dataset('company')
    assert child.sessions is app.sessions and child.pairing is app.pairing and child.approvals is app.approvals
    s = app.sessions
    sid = s.create()['id']
    s.data[sid]['messages'].append({'status': 'queued'})
    s.save()
    assert Sessions(s.directory).snapshot(sid)['messages'][0]['status'] == 'interrupted'
