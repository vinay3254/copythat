"""Authenticated memory routes; remote destructive actions use Allow once."""
from urllib.parse import parse_qs, urlsplit


def route(handler, app, method, path, body=None):
    if path != '/api/memory' and not path.startswith('/api/memory/'):
        return False
    store = app.memory
    body = body or {}
    try:
        if method == 'GET' and path == '/api/memory':
            query = parse_qs(urlsplit(handler.path).query).get('q', [''])[0]
            items = store.list()
            if query:
                ids = {r.id for r in store.search(query[:4000], 1000)}
                items = [m for m in items if m['id'] in ids]
            handler._json(200, {'memories': items, 'settings': store.settings()})
        elif method == 'POST' and path == '/api/memory':
            if body.get('id') is not None:
                item = store.update(body['id'], text=body.get('text'), pinned=body.get('pinned'))
            else:
                item = store.add(body.get('text'), source=body.get('source', 'user'), pinned=body.get('pinned', False))
            app.sessions.broadcast('memory', {'kind': 'saved', 'id': item['id']})
            handler._json(200, {'memory': item})
        elif method == 'POST' and path in ('/api/memory/delete', '/api/memory/clear'):
            if path.endswith('/delete'):
                store._number(body.get('id'))
            if handler.actor != 'laptop' and not handler.require_approval(
                    'delete_memory' if path.endswith('/delete') else 'clear_memory', body):
                return True
            if path.endswith('/delete'):
                store.delete(body['id'])
            else:
                store.clear()
            app.sessions.broadcast('memory', {'kind': 'forgotten'})
            handler._json(200, {'ok': True})
        elif method == 'POST' and path == '/api/memory/settings':
            settings = store.set_settings(**body)
            app.sessions.broadcast('memory', {'kind': 'settings'})
            handler._json(200, {'settings': settings})
        else:
            handler._json(404, {'error': 'Unknown memory operation'})
    except (ValueError, TypeError):
        handler._json(400, {'error': 'Invalid memory text, ID or settings'})
    except KeyError:
        handler._json(404, {'error': 'Memory not found'})
    return True
