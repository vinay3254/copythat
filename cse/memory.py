"""Explicit user memories and conservatively validated answer reuse."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import threading
from collections.abc import Mapping
from pathlib import Path

from cse.search import tokenize
from cse.types import Record, Source


_UNSET = object()


def capture_text(message: str) -> str | None:
    match = re.match(r'^(?:remember|note that|from now on)\b[\s:,\-]*(.*)$', message.strip(), re.I | re.S)
    return match[1].strip() or None if match else None


def normalized(text):
    return ' '.join(re.findall(r'\w+', text.casefold()))


def _match(query):
    return ' OR '.join('"' + t + '"' for t in tokenize(query) if t.isalnum())


class MemoryStore:
    def __init__(self, path=Path('reports/memory.db')):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.fchmod(fd, 0o600)
        os.close(fd)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS memories(n INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL, source TEXT NOT NULL, pinned INTEGER NOT NULL, date TEXT NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(text);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS answers(n INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT,
                dataset TEXT, payload TEXT, created TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS answer_fts USING fts5(question);
        ''')
        self.records = _MemoryRecords(self)

    def settings(self):
        with self.lock:
            values = dict(self.db.execute('SELECT key,value FROM settings'))
        return {key: bool(values.get(key, 1)) for key in ('enabled', 'answer_reuse')}

    def set_settings(self, **values):
        if any(k not in ('enabled', 'answer_reuse') or type(v) is not bool for k, v in values.items()):
            raise ValueError('Settings must be boolean')
        with self.lock, self.db:
            self.db.executemany('INSERT OR REPLACE INTO settings VALUES (?,?)', values.items())
        return self.settings()

    @staticmethod
    def _text(text):
        if not isinstance(text, str) or not text.strip() or len(text) > 20000 or '\x00' in text:
            raise ValueError('Memory text must be 1–20000 characters')
        return text.strip()

    @staticmethod
    def _number(mid):
        if not isinstance(mid, str) or not re.fullmatch(r'MEM-[1-9][0-9]*', mid):
            raise ValueError('Invalid memory ID')
        return int(mid[4:])

    @staticmethod
    def _item(row):
        return dict(id=f"MEM-{row['n']}", text=row['text'], source=row['source'],
                    pinned=bool(row['pinned']), date=row['date'])

    def add(self, text, source='user', pinned=False):
        text = self._text(text)
        if source not in ('user', 'auto') or type(pinned) is not bool:
            raise ValueError('Invalid source or pin')
        with self.lock, self.db:
            n = self.db.execute('INSERT INTO memories(text,source,pinned,date) VALUES (?,?,?,?)',
                                (text, source, pinned, dt.datetime.now(dt.timezone.utc).isoformat())).lastrowid
            self.db.execute('INSERT INTO memory_fts(rowid,text) VALUES (?,?)', (n, text))
            return self._item(self.db.execute('SELECT * FROM memories WHERE n=?', (n,)).fetchone())

    def update(self, mid, text=None, pinned=None):
        n = self._number(mid)
        if pinned is not None and type(pinned) is not bool:
            raise ValueError('Pin must be boolean')
        with self.lock, self.db:
            row = self.db.execute('SELECT * FROM memories WHERE n=?', (n,)).fetchone()
            if row is None:
                raise KeyError(mid)
            text = row['text'] if text is None else self._text(text)
            self.db.execute('UPDATE memories SET text=?,pinned=?,date=? WHERE n=?',
                            (text, row['pinned'] if pinned is None else pinned,
                             dt.datetime.now(dt.timezone.utc).isoformat(), n))
            self.db.execute('DELETE FROM memory_fts WHERE rowid=?', (n,))
            self.db.execute('INSERT INTO memory_fts(rowid,text) VALUES (?,?)', (n, text))
            return self._item(self.db.execute('SELECT * FROM memories WHERE n=?', (n,)).fetchone())

    def delete(self, mid):
        n = self._number(mid)
        with self.lock, self.db:
            self.db.execute('DELETE FROM memories WHERE n=?', (n,))
            self.db.execute('DELETE FROM memory_fts WHERE rowid=?', (n,))
            # Forgetting also removes answer snapshots that might contain the fact.
            self._clear_answers()

    def _clear_answers(self):
        self.db.execute('DELETE FROM answers')
        self.db.execute('DELETE FROM answer_fts')

    def clear(self):
        with self.lock, self.db:
            self.db.execute('DELETE FROM memories')
            self.db.execute('DELETE FROM memory_fts')
            self._clear_answers()

    def list(self):
        with self.lock:
            return [self._item(r) for r in self.db.execute('SELECT * FROM memories ORDER BY pinned DESC,n DESC')]

    def get(self, mid):
        n = self._number(mid)
        with self.lock:
            row = self.db.execute('SELECT * FROM memories WHERE n=?', (n,)).fetchone()
        if row is None:
            return None
        return Record(id=mid, source='memory', text=row['text'], date=dt.datetime.fromisoformat(row['date']).astimezone().date(),
                      kind='memory', author='User', topic='memory:' + mid)

    def search(self, query, k):
        match = _match(query)
        if not match or k <= 0:
            return []
        with self.lock:
            rows = self.db.execute('SELECT m.n FROM memory_fts f JOIN memories m ON m.n=f.rowid '
                                   'WHERE memory_fts MATCH ? ORDER BY m.pinned DESC,bm25(memory_fts) LIMIT ?',
                                   (match, k)).fetchall()
            return [self.get(f'MEM-{r[0]}') for r in rows]

    @staticmethod
    def _snapshot(connector, question, citations):
        """Refresh source searches as well as id lookup; fail closed on incomplete checks."""
        records = getattr(connector, 'records', {})
        cited = {cid: records[cid].model_dump(mode='json') for cid in citations if cid in records}
        if len(cited) != len(set(citations)):
            raise LookupError('cited_record_missing')
        sources = connector.sources()
        # MCP adapters swallow transport errors and retain a cache of old records.
        # They cannot currently certify freshness, so never reuse with one enabled.
        if any('mcp' in s.record_types for s in sources):
            raise LookupError('freshness_unverifiable')
        queries = {question} | {r['topic'].replace('_', ' ') for r in cited.values() if r.get('topic')}
        found = {}
        for source in sources:
            for query in queries:
                hits = connector.search(source.name, query, 1000)
                if len(hits) >= 1000:
                    raise LookupError('freshness_check_truncated')
                for record in hits:
                    found[record.id] = record.model_dump(mode='json')
        # The live search must still return every cited record (cached mappings alone are insufficient).
        if any(cid not in found for cid in cited):
            raise LookupError('cited_record_missing')
        return dict(cited=cited, records=found, sources=sorted(s.name for s in sources))

    def prepare_answer(self, question, connector, records_used):
        """Freeze the evidence before generation; an edit during generation invalidates reuse."""
        try:
            baseline = self._snapshot(connector, question, list(records_used))
            expected = {cid: record.model_dump(mode='json') for cid, record in records_used.items()}
            if baseline['cited'] != expected:
                return None
            return baseline
        except Exception:
            return None

    def save_answer(self, result, dataset, connector, baseline=_UNSET):
        if not self.settings()['enabled']:
            return
        snapshot = None
        versions = {}
        try:
            records = getattr(connector, 'records', {})
            versions = {cid: records[cid].model_dump(mode='json') for cid in result.citations if cid in records}
            if result.action == 'answered' and result.citations:
                current = self._snapshot(connector, result.question, result.citations)
                if baseline is _UNSET:
                    snapshot = current
                elif baseline is not None:
                    # Preparation can include more evidence than the final citation subset.
                    same_cites = all(baseline['cited'].get(cid) == record for cid, record in current['cited'].items())
                    no_new_records = all(baseline['records'].get(cid) == record for cid, record in current['records'].items())
                    if same_cites and no_new_records and baseline['sources'] == current['sources']:
                        snapshot = current
        except Exception:
            pass
        payload = dict(answer=result.answer, citations=result.citations, action=result.action,
                       versions=versions, snapshot=snapshot)
        with self.lock, self.db:
            n = self.db.execute('INSERT INTO answers(question,dataset,payload,created) VALUES (?,?,?,?)',
                                (normalized(result.question), dataset, json.dumps(payload),
                                 dt.datetime.now(dt.timezone.utc).isoformat())).lastrowid
            self.db.execute('INSERT INTO answer_fts(rowid,question) VALUES (?,?)', (n, result.question))

    def reuse(self, question, dataset, connector):
        if not all(self.settings().values()):
            return None, 'disabled'
        norm = normalized(question)
        match = _match(question)
        with self.lock:
            rows = self.db.execute('SELECT * FROM answers WHERE dataset=? AND question=? ORDER BY n DESC LIMIT 20',
                                   (dataset, norm)).fetchall()
            if not rows and match:
                rows = self.db.execute('SELECT a.* FROM answer_fts f JOIN answers a ON a.n=f.rowid '
                                       'WHERE answer_fts MATCH ? AND a.dataset=? ORDER BY bm25(answer_fts) LIMIT 20',
                                       (match, dataset)).fetchall()
        for row in rows:
            a, b = set(tokenize(question)), set(tokenize(row['question']))
            if norm != row['question'] and (not a or len(a & b) / len(a | b) < .85):
                continue
            payload = json.loads(row['payload'])
            if payload.get('action') != 'answered' or not payload.get('snapshot'):
                continue
            try:
                current = self._snapshot(connector, question, payload['citations'])
            except LookupError as exc:
                return None, str(exc)
            except Exception:
                return None, 'freshness_check_failed'
            old = payload['snapshot']
            if current['cited'] != old['cited']:
                return None, 'cited_record_changed'
            if current['sources'] != old['sources']:
                return None, 'sources_changed'
            if current['records'] != old['records']:
                return None, 'newer_topic_record'
            return payload, 'validated'
        return None, 'no_match'


class _MemoryRecords(Mapping):
    def __init__(self, store):
        self.store = store
    def __getitem__(self, key):
        record = self.store.get(key)
        if record is None:
            raise KeyError(key)
        return record
    def __iter__(self):
        return iter(m['id'] for m in self.store.list())
    def __len__(self):
        return len(self.store.list())


class _MergedRecords(Mapping):
    def __init__(self, inner, store):
        self.inner, self.store = inner, store
    def __getitem__(self, key):
        if isinstance(key, str) and key.startswith('MEM-'):
            if not self.store.settings()['enabled']:
                raise KeyError(key)
            return self.store.records[key]
        return self.inner[key]
    def __iter__(self):
        yield from self.inner
        if self.store.settings()['enabled']:
            yield from self.store.records
    def __len__(self):
        return len(self.inner) + (len(self.store.records) if self.store.settings()['enabled'] else 0)


class MemoryConnector:
    def __init__(self, inner, store):
        self.inner, self.memory_store = inner, store
        self.records = _MergedRecords(getattr(inner, 'records', {}), store)
    def __getattr__(self, name):
        return getattr(self.inner, name)
    def sources(self):
        out = list(self.inner.sources())
        if self.memory_store.settings()['enabled'] and self.memory_store.list():
            out.append(Source(name='memory', description='Facts and preferences the user asked CopyThat to remember',
                              record_types=['memory'], authority_prior=.95))
        return out
    def search(self, source, query, k):
        if source == 'memory':
            return self.memory_store.search(query, k) if self.memory_store.settings()['enabled'] else []
        return self.inner.search(source, query, k)
