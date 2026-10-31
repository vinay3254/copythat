"""Persisted sessions and thread-safe fan-out, inspired by Hermes' SSE delivery.

Each subscriber owns a bounded Queue. Subscription and replay are atomic with
publication; slow readers disconnect and restore from a persisted snapshot.
"""
import copy
import json
import queue
import secrets
import threading
import time
from collections import deque
from .storage import secure_dir, read_json, write_json, text


class Cancelled(Exception):
    pass


def finish_activity(message, status):
    for live in message.get('live', {}).values():
        for step in live.get('steps', []):
            if step['status'] == 'running':
                step.update(status=status, duration_s=max(0, time.time() - step['started_at']))


def frame(event):
    return f"id: {event['id']}\nevent: {event['event']}\ndata: {json.dumps(event['data'], default=str)}\n\n".encode()


class Sessions:
    def __init__(self, directory):
        self.directory = secure_dir(directory)
        self.lock = threading.RLock()
        self.data = read_json(self.directory / 'sessions.json', {})
        self.watchers = {}
        self.running = {}
        self.waiting = {}
        for session in self.data.values():
            for m in session['messages']:
                if m['status'] in ('running', 'queued', 'stopping'):
                    m['status'] = 'interrupted'
                    finish_activity(m, 'interrupted')
        self.save()

    def save(self):
        write_json(self.directory / 'sessions.json', self.data)

    def create(self, title='New conversation'):
        with self.lock:
            sid = secrets.token_hex(16)
            self.data[sid] = {'id': sid, 'title': text(title, 100), 'messages': [], 'events': [], 'sequence': 0}
            self.save()
            return self.snapshot(sid)

    def list(self):
        with self.lock:
            return [{'id': s['id'], 'title': s['title']} for s in self.data.values()]

    def snapshot(self, sid):
        with self.lock:
            s = self.data[sid]
            return copy.deepcopy({k: v for k, v in s.items() if k != 'events'})

    def emit(self, sid, kind, payload):
        with self.lock:
            s = self.data[sid]
            s['sequence'] += 1
            event = {'id': s['sequence'], 'event': kind, 'data': copy.deepcopy(payload)}
            s['events'].append(event)
            s['events'] = s['events'][-256:]
            self.save()
            for _, q in self.watchers.get(sid, []):
                try:
                    q.put_nowait(event)
                except queue.Full:
                    # A single reset marker replaces the backlog. Closing the
                    # stream makes EventSource reconnect and receive a snapshot.
                    while True:
                        try:
                            q.get_nowait()
                        except queue.Empty:
                            break
                    q.put_nowait(None)
            return event

    def broadcast(self, kind, payload):
        with self.lock:
            for sid in self.data:
                self.emit(sid, kind, payload)
            if kind == 'device' and payload.get('kind') == 'revoked':
                for watchers in self.watchers.values():
                    for device, q in watchers:
                        if device == payload['device_id']:
                            while True:
                                try:
                                    q.get_nowait()
                                except queue.Empty:
                                    break
                            q.put_nowait(None)

    def subscribe(self, sid, device, last_id):
        with self.lock:
            s = self.data[sid]
            if sum(d == device for watchers in self.watchers.values() for d, _ in watchers) >= 3:
                raise ValueError('Too many live connections')
            q = queue.Queue(maxsize=300)
            events = s['events']
            if last_id is None or last_id > s['sequence'] or (events and last_id < events[0]['id'] - 1):
                q.put({'id': s['sequence'], 'event': 'snapshot', 'data': self.snapshot(sid)})
            else:
                for event in events:
                    if event['id'] > last_id:
                        q.put(event)
            already_connected = any(d == device for watchers in self.watchers.values() for d, _ in watchers)
            self.watchers.setdefault(sid, []).append((device, q))
            self.emit(sid, 'presence', self.presence(sid))
            if not already_connected and device not in ('laptop', 'script'):
                self.broadcast('device', {'kind': 'connected', 'device_id': device})
            return q

    def unsubscribe(self, sid, q):
        with self.lock:
            self.watchers[sid] = [(d, w) for d, w in self.watchers.get(sid, []) if w is not q]
            self.emit(sid, 'presence', self.presence(sid))

    def presence(self, sid):
        return {'connected': sorted(set(d for d, _ in self.watchers.get(sid, [])))}

    def submit(self, sid, body, device, run):
        with self.lock:
            s = self.data[sid]
            if len(self.waiting.get(sid, [])) >= 20 or len(s['messages']) >= 500:
                raise ValueError('Conversation limit reached; create a new session')
            message = {'id': secrets.token_hex(16), 'request': copy.deepcopy(body), 'device': device,
                       'status': 'queued', 'live': {}, 'created_at': time.time()}
            s['messages'].append(message)
            if len(s['messages']) == 1:
                s['title'] = body['question'][:80]
            self.waiting.setdefault(sid, deque()).append((message, run))
            self.emit(sid, 'queued', message)
            if sid not in self.running:
                self.running[sid] = threading.Event()
                threading.Thread(target=self._worker, args=(sid,), daemon=True).start()
            return copy.deepcopy(message)

    def _worker(self, sid):
        while True:
            with self.lock:
                if not self.waiting[sid]:
                    del self.running[sid]
                    return
                message, run = self.waiting[sid].popleft()
                stop = self.running[sid]
                message['status'] = 'running'
                self.emit(sid, 'running', {'message_id': message['id']})
            def progress(kind, payload):
                if stop.is_set():
                    raise Cancelled()
                with self.lock:
                    system = payload.get('system', 'engine')
                    live = message['live'].setdefault(system, {})
                    if kind == 'answer_delta':
                        live['text'] = live.get('text', '') + payload.get('text', '')
                    elif kind == 'system_done':
                        live['response'] = payload['response']
                    elif kind in ('stage', 'usage'):
                        live.update(payload)
                    elif kind == 'activity':
                        steps = live.setdefault('steps', [])
                        step = copy.deepcopy(payload['step'])
                        existing = next((i for i, old in enumerate(steps) if old['id'] == step['id']), None)
                        if existing is None:
                            steps.append(step)
                            del steps[:-200]
                        else:
                            steps[existing] = step
                    self.emit(sid, kind, {'message_id': message['id'], **payload})
            try:
                if stop.is_set():
                    raise Cancelled()
                answer = run(message['request'], progress)
                with self.lock:
                    if stop.is_set():
                        raise Cancelled()
                    message.update(status='done', answer=answer)
                    self.emit(sid, 'done', {'message_id': message['id'], 'answer': answer})
                    self.broadcast('notification', {'kind': 'answer', 'session_id': sid, 'message_id': message['id']})
            except Exception as exc:
                with self.lock:
                    message['status'] = 'cancelled' if stop.is_set() or isinstance(exc, Cancelled) else 'error'
                    finish_activity(message, message['status'])
                    self.emit(sid, message['status'], {'message_id': message['id'], 'error': 'Search stopped' if message['status'] == 'cancelled' else 'Search failed; try again'})

            finally:
                with self.lock:
                    self.running[sid] = threading.Event()

    def stop(self, sid):
        with self.lock:
            if sid not in self.data:
                raise KeyError(sid)
            if sid in self.running:
                self.running[sid].set()
                for m in self.data[sid]['messages']:
                    if m['status'] == 'running':
                        m['status'] = 'stopping'
                self.emit(sid, 'stopping', {})
