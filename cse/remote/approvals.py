"""Hermes-style one-operation, fail-closed approvals with a secret-free audit."""
import json
import os
import secrets
import threading
import time
from .storage import secure_dir


class Approvals:
    def __init__(self, directory, notify=lambda *args: None, clock=time.time):
        self.directory = secure_dir(directory)
        self.clock, self.notify = clock, notify
        self.lock = threading.RLock()
        self.pending = {}

    def audit(self, entry):
        path = self.directory / 'audit.jsonl'
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'a') as stream:
            stream.write(json.dumps(entry) + '\n')

    def expire(self):
        for a in self.pending.values():
            if a['status'] in ('pending', 'once') and a['expires'] <= self.clock():
                a['status'] = 'expired'
                self.audit({'id': a['id'], 'action': a['action'], 'decision': 'expired', 'at': self.clock()})
                self.notify('approval', self.public(a))

    @staticmethod
    def public(a):
        return {k: v for k, v in a.items() if k != 'binding'}

    def list(self):
        with self.lock:
            self.expire()
            return [self.public(a) for a in self.pending.values() if a['status'] == 'pending']

    def require(self, action, binding, actor, approval_id=None, local_only=False, description=''):
        with self.lock:
            self.expire()
            if approval_id:
                a = self.pending.get(approval_id)
                if not a or a['binding'] != binding or a['requester'] != actor or a['status'] != 'once':
                    raise PermissionError('Approval missing, denied, expired or already used')
                a['status'] = 'used'
                return None
            if len(self.pending) >= 1000:
                self.pending = {k: a for k, a in self.pending.items() if a['status'] in ('pending', 'once') and a['expires'] > self.clock()}
            if sum(a['status'] in ('pending', 'once') for a in self.pending.values()) >= 100:
                raise ValueError('Too many pending approvals')
            a = {'id': secrets.token_hex(16), 'action': action, 'binding': binding, 'description': description,
                 'requester': actor, 'status': 'pending', 'expires': self.clock() + 300,
                 'local_only': local_only, 'choices': ['once', 'deny']}
            self.pending[a['id']] = a
            self.audit({'id': a['id'], 'action': action, 'decision': 'requested', 'requester': actor, 'at': self.clock()})
            self.notify('approval', self.public(a))
            self.notify('notification', {'kind': 'approval'})
            return self.public(a)

    def decide(self, aid, choice, actor):
        if choice not in ('once', 'deny'):
            raise ValueError('Choose once or deny')
        with self.lock:
            self.expire()
            a = self.pending[aid]
            if a['status'] != 'pending':
                raise ValueError('Approval is no longer pending')
            if a['local_only'] and actor != 'laptop':
                raise PermissionError('Final confirmation must be on the laptop')
            a['status'] = choice
            self.audit({'id': aid, 'action': a['action'], 'decision': choice, 'decider': actor, 'at': self.clock()})
            self.notify('approval', self.public(a))
            return self.public(a)

    def status(self, aid):
        with self.lock:
            self.expire()
            a = self.pending[aid]
            if a['status'] == 'once' and a['expires'] <= self.clock():
                a['status'] = 'expired'
            return self.public(a)
