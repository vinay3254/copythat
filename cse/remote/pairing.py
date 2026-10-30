"""Hermes-inspired pairing rules; codes are visible only to the two pairing screens."""
import hashlib
import secrets
import threading
import time
from .storage import secure_dir, read_json, write_json, text

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
TTL = 600


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Pairing:
    def __init__(self, directory, notify=lambda *args: None, clock=time.time):
        self.directory = secure_dir(directory)
        self.clock, self.notify = clock, notify
        self.lock = threading.RLock()
        self.state = read_json(self.directory / 'devices.json', {'devices': {}, 'rates': {}, 'failures': 0, 'locked_until': 0})
        self.links, self.pending = {}, {}

    def save(self):
        write_json(self.directory / 'devices.json', self.state)

    def cleanup(self):
        now = self.clock()
        self.links = {k: v for k, v in self.links.items() if v > now}
        self.pending = {k: v for k, v in self.pending.items() if v['expires'] > now}
        self.state['rates'] = {k: v for k, v in self.state['rates'].items() if v + TTL > now}

    def link(self):
        with self.lock:
            self.cleanup()
            if len(self.links) >= 3:
                raise ValueError('Three pairing links already active; wait for expiry')
            secret = secrets.token_urlsafe(32)
            self.links[digest(secret)] = self.clock() + TTL
            return secret

    def request(self, link, ip, agent):
        text(link, 100)
        with self.lock:
            self.cleanup()
            rate = digest(ip)
            if self.state['locked_until'] > self.clock() or rate in self.state['rates']:
                raise ValueError('Pairing rate limited or locked; try later')
            if len(self.pending) >= 3:
                raise ValueError('Three pairing requests already pending')
            if digest(link) not in self.links:
                self.failed()
                raise ValueError('Pairing link invalid or expired')
            del self.links[digest(link)]
            proof = secrets.token_urlsafe(32)
            code = ''.join(secrets.choice(ALPHABET) for _ in range(8))
            request_id = secrets.token_hex(16)
            name = 'Phone' if any(s in agent for s in ('Mobile', 'Android', 'iPhone')) else 'Browser'
            self.pending[request_id] = {'id': request_id, 'proof': digest(proof), 'code': code,
                'expires': self.clock() + TTL, 'name': name, 'ip': ip, 'status': 'pending'}
            self.state['rates'][rate] = self.clock()
            self.save()
            return {'id': request_id, 'code': code, 'expires': self.clock() + TTL}, proof

    def failed(self):
        self.state['failures'] += 1
        if self.state['failures'] >= 5:
            self.state['locked_until'] = self.clock() + 3600
            self.state['failures'] = 0
        self.save()

    def list_pending(self):
        with self.lock:
            self.cleanup()
            return [{k: v for k, v in p.items() if k != 'proof'} for p in self.pending.values() if p['status'] == 'pending']

    def decide(self, request_id, code, allow):
        with self.lock:
            self.cleanup()
            if self.state['locked_until'] > self.clock():
                raise ValueError('Pairing locked; try later')
            p = self.pending.get(request_id)
            if not p or p['status'] != 'pending' or not secrets.compare_digest(p['code'], text(code, 8)):
                self.failed()
                raise ValueError('Pairing code invalid or expired')
            p['status'] = 'approved' if allow else 'denied'
            self.state['failures'] = 0
            self.save()

    def claim(self, request_id, proof):
        with self.lock:
            self.cleanup()
            p = self.pending.get(request_id)
            if not p or not secrets.compare_digest(p['proof'], digest(proof)):
                raise ValueError('Pairing request invalid or expired')
            if p['status'] != 'approved':
                return {'status': p['status']}, None
            token, device_id = secrets.token_urlsafe(32), secrets.token_hex(16)
            self.state['devices'][device_id] = {'id': device_id, 'hash': digest(token), 'name': p['name'],
                'paired_at': self.clock(), 'last_seen': self.clock(), 'ip': p['ip'], 'revoked': False, 'mute': False}
            del self.pending[request_id]
            self.save()
            self.notify('device', {'kind': 'paired', 'device_id': device_id})
            return {'status': 'paired'}, token

    def authenticate(self, token, ip=None):
        if not token or len(token) > 200:
            return None
        with self.lock:
            for device in self.state['devices'].values():
                if not device['revoked'] and secrets.compare_digest(device['hash'], digest(token)):
                    if ip is not None:
                        device['ip'], device['last_seen'] = ip, self.clock()
                        self.save()
                    return device['id']
        return None

    def active(self, device_id):
        with self.lock:
            return device_id in ('laptop', 'script') or bool(self.state['devices'].get(device_id) and not self.state['devices'][device_id]['revoked'])

    def devices(self):
        with self.lock:
            return [{k: v for k, v in d.items() if k != 'hash'} for d in self.state['devices'].values()]

    def update(self, device_id, body):
        with self.lock:
            d = self.state['devices'][device_id]
            if 'name' in body:
                d['name'] = text(body['name'], 80)
            if 'mute' in body:
                if type(body['mute']) is not bool:
                    raise ValueError('mute must be boolean')
                d['mute'] = body['mute']
            self.save()

    def revoke(self, device_id):
        with self.lock:
            self.state['devices'][device_id]['revoked'] = True
            self.save()
        self.notify('device', {'kind': 'revoked', 'device_id': device_id})
