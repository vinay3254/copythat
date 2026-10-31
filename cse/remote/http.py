"""HTTP routes for pairing, devices, sessions and approvals."""
import hashlib
import json
import queue
from http.cookies import SimpleCookie
from urllib.parse import urlsplit
from .storage import text
from .sessions import frame


def cookie(headers, name):
    try:
        cookies = SimpleCookie(headers.get('Cookie', ''))
        return cookies[name].value if name in cookies else ''
    except Exception:
        return ''


def set_cookie(handler, name, value, age=31536000):
    secure = '; Secure' if handler.headers.get('cf-ray') or handler.headers.get('X-Forwarded-Proto') == 'https' else ''
    return f'{name}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}'


def validate_query(body):
    question = text(body.get('question'), 4000)
    mode = body.get('mode', 'engine')
    dataset = body.get('dataset')
    budget = body.get('budget', 6)
    if mode not in ('engine', 'llm_sql', 'long_context', 'compare'):
        raise ValueError('Invalid mode')
    if dataset is not None and dataset not in ('mock', 'company', 'company_large', 'kafka'):
        raise ValueError('Invalid dataset')
    if type(budget) is not int or not 0 <= budget <= 20:
        raise ValueError('Invalid budget')
    adaptive = body.get('adaptive', False)
    compare = body.get('compare', [])
    if type(adaptive) is not bool or not isinstance(compare, list) or len(compare) > 2 or any(c not in ('B0', 'B1') for c in compare):
        raise ValueError('Invalid settings')
    from cse.scope import parse_sources
    return dict(question=question, mode=mode, dataset=dataset, budget=budget, adaptive=adaptive, compare=compare,
                sources=parse_sources(body.get('sources')))


def route(h, app, method, path, body=None):
    """Return True for handled routes. Authentication runs in WebApp's handler."""
    parts = path.strip('/').split('/')
    pairing, sessions, approvals = app.pairing, app.sessions, app.approvals
    actor = getattr(h, 'actor', 'laptop')
    local = actor == 'laptop'
    try:
        if path == '/api/remote/whoami':
            device = next((d for d in pairing.devices() if d['id'] == actor), {})
            h._json(200, {'local': local, 'device': actor, 'mute': device.get('mute', False)})
        elif path == '/api/remote/pair/request' and method == 'POST':
            result, proof = pairing.request(body.get('link'), h.remote_ip(), h.headers.get('User-Agent', '')[:500])
            h._json(200, result, {'Set-Cookie': set_cookie(h, 'cse_pair', proof, 600)})
        elif path == '/api/remote/pair/claim' and method == 'POST':
            result, token = pairing.claim(text(body.get('id'), 32), cookie(h.headers, 'cse_pair'))
            headers = {'Set-Cookie': set_cookie(h, 'cse_device', token)} if token else None
            h._json(200, result, headers)
        elif path == '/api/remote/pair/pending' and method == 'GET' and local:
            h._json(200, {'pending': pairing.list_pending()})
        elif path == '/api/remote/pair/decide' and method == 'POST' and local:
            if type(body.get('allow')) is not bool:
                raise ValueError('allow must be boolean')
            pairing.decide(text(body.get('id'), 32), body.get('code'), body['allow'])
            h._json(200, {'ok': True})
        elif path == '/api/remote/devices' and method == 'GET' and local:
            h._json(200, {'devices': pairing.devices()})
        elif path == '/api/remote/device' and method == 'POST':
            did = text(body.get('id', actor), 32)
            if not local and did != actor:
                raise PermissionError('Only the laptop can edit other devices')
            pairing.update(did, body)
            h._json(200, {'ok': True})
        elif path == '/api/remote/revoke' and method == 'POST' and local:
            did = text(body.get('id'), 32)
            if did not in pairing.state['devices']:
                raise KeyError(did)
            if len([d for d in pairing.devices() if not d['revoked']]) == 1 and not h.require_approval('revoke_last_device', body):
                return True
            pairing.revoke(did)
            h._json(200, {'ok': True})
        elif path == '/api/remote/approvals' and method == 'GET':
            h._json(200, {'approvals': approvals.list()})
        elif len(parts) == 4 and parts[:3] == ['api', 'remote', 'approvals']:
            aid = text(parts[3], 32)
            if method == 'POST':
                if actor == 'script':
                    raise PermissionError('A paired device or laptop must decide')
                h._json(200, approvals.decide(aid, body.get('choice'), actor))
            else:
                h._json(200, approvals.status(aid))
        elif path == '/api/remote/audit' and method == 'GET' and local:
            p = approvals.directory / 'audit.jsonl'
            h._json(200, {'audit': [json.loads(line) for line in p.read_text().splitlines()[-200:]] if p.exists() else []})
        elif path == '/api/remote/tunnel' and method == 'POST':
            if not h.require_approval('start_tunnel', body):
                return True
            from cse.tunnel import CloudflareTunnel
            with app.state_lock:
                if not getattr(app, 'tunnel', None) or not app.tunnel_url:
                    app.tunnel = CloudflareTunnel(app.port)
                    app.tunnel_url = app.tunnel.start()
            h._json(200, {'active': bool(app.tunnel_url)})
        elif path == '/api/sessions':
            if method == 'POST':
                h._json(201, sessions.create(body.get('title', 'New conversation')))
            else:
                h._json(200, {'sessions': sessions.list()})
        elif len(parts) in (3, 4) and parts[:2] == ['api', 'sessions']:
            sid = text(parts[2], 32)
            if len(parts) == 3 and method == 'GET':
                h._json(200, sessions.snapshot(sid))
            elif len(parts) == 4 and parts[3] == 'events' and method == 'GET':
                last = h.headers.get('Last-Event-ID')
                last = int(last) if last is not None else None
                if last is not None and last < 0:
                    raise ValueError('Invalid event ID')
                q = sessions.subscribe(sid, actor, last)
                h.send_response(200)
                h.send_header('Content-Type', 'text/event-stream')
                h.send_header('Cache-Control', 'no-store')
                h.send_header('X-Accel-Buffering', 'no')
                h.send_header('Connection', 'close')
                h.end_headers()
                h.close_connection = True
                h.connection.settimeout(20)
                try:
                    while pairing.active(actor):
                        try:
                            event = q.get(timeout=15)
                        except queue.Empty:
                            h.wfile.write(b': heartbeat\n\n')
                        else:
                            if event is None or not pairing.active(actor):
                                break
                            h.wfile.write(frame(event))
                        h.wfile.flush()
                except (OSError, TimeoutError):
                    pass
                finally:
                    sessions.unsubscribe(sid, q)
            elif len(parts) == 4 and parts[3] == 'ask' and method == 'POST':
                request = validate_query(body)
                request_app = app.for_dataset(request['dataset'])
                def run(b, progress):
                    return request_app.ask(b['question'], b['budget'], b['compare'], b['adaptive'], mode=b['mode'], progress=progress, sources=b.get('sources'))
                h._json(202, sessions.submit(sid, request, actor, run))
            elif len(parts) == 4 and parts[3] == 'stop' and method == 'POST':
                sessions.stop(sid)
                h._json(200, {'ok': True})
            else:
                h._json(404, {'error': 'Unknown session operation'})
        elif path.startswith('/api/remote/'):
            h._json(403, {'error': 'This action requires the laptop'})
        else:
            return False
    except PermissionError:
        h._json(403, {'error': 'Approval required or laptop-only action'})
    except KeyError:
        h._json(404, {'error': 'Not found'})
    except (ValueError, TypeError):
        h._json(400, {'error': 'Invalid, expired or rate-limited request'})
    return True


def binding(path, body):
    return hashlib.sha256(json.dumps([path, {k: v for k, v in body.items() if k != 'approval_id'}], sort_keys=True).encode()).hexdigest()
