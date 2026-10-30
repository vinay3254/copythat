"""Read-only SQLite/FTS company connector with a lazy record mapping."""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from cse.types import Record, Source

TABLES = {'people': ('people', 'pid'), 'projects': ('projects', 'prid'), 'tickets': ('tickets', 'tid'), 'docs': ('docs', 'did'), 'conversations': ('messages', 'mid')}
ROLES = {'Lead Engineer': 'lead_engineer', 'Senior Engineer': 'engineer', 'Engineer': 'engineer', 'Junior Engineer': 'intern', 'Product Manager': 'pm', 'Engineering Manager': 'lead_engineer'}


class Records(Mapping[str, Record]):
    def __init__(self, connector):
        self.connector = connector

    def __getitem__(self, key: str) -> Record:
        with self.connector.connect() as db:
            for source, (table, column) in TABLES.items():
                row = db.execute(f'SELECT * FROM {table} WHERE {column}=?', (key,)).fetchone()
                if row:
                    return self.connector.render(db, source, row)
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        with self.connector.connect() as db:
            for table, column in TABLES.values():
                for row in db.execute(f'SELECT {column} FROM {table} ORDER BY id'):
                    yield row[0]

    def __len__(self) -> int:
        with self.connector.connect() as db:
            return sum(db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t, _ in TABLES.values())


class SQLiteConnector:
    def __init__(self, path: Path = Path('data/company.db')):
        self.path = Path(path).resolve()
        self.data_dir = self.path.with_suffix('')
        self.records = Records(self)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    def sources(self) -> list[Source]:
        descriptions = {
            'people': ('Employee directory: current roles, teams, biographies, managers and employment dates.', .9),
            'projects': ('Project registry: current owners, status, renamed projects and former names.', .95),
            'tickets': ('Engineering tickets: approved current changes, incidents, resolutions and assignments.', .85),
            'docs': ('Technical documentation and runbooks; may contain older configurations.', .8),
            'conversations': ('Team chat, informal guesses and office chatter; verify claims with official sources.', .4),
        }
        return [Source(name=n, description=d, authority_prior=p) for n, (d, p) in descriptions.items()]

    def render(self, db, source, row) -> Record:
        table, column = TABLES[source]
        values = dict(row)
        pid = values.get('author_pid') or values.get('owner_pid') or values.get('pid')
        person = db.execute('SELECT * FROM people WHERE pid=?', (pid,)).fetchone() if pid else None
        text = '; '.join(f'{k}: {v}' for k, v in values.items() if k != 'id' and v is not None)
        if person:
            text += f"; author/owner: {person['name']} ({person['role']}, {person['team']})"
        for key in ('assignee_pid', 'manager_pid'):
            other = db.execute('SELECT name, role FROM people WHERE pid=?', (values.get(key),)).fetchone()
            if other:
                text += f'; {key}: {other[0]} ({other[1]})'
        if source == 'people':
            history = db.execute('SELECT role, team, start, end FROM role_history WHERE pid=? ORDER BY start', (pid,)).fetchall()
            text += '; role history: ' + '; '.join(f'{r[0]} in {r[1]} from {r[2]} to {r[3] or "present"}' for r in history)
        stamp = next((values[k] for k in ('updated', 'resolved', 'created', 'ts', 'started', 'joined') if values.get(k)), None)
        topic = values.get('prid') or values.get('pid') or pid
        if source == 'conversations':
            for project in db.execute('SELECT prid, name, old_name FROM projects ORDER BY length(name) DESC'):
                if any(name and re.search(r'\b' + re.escape(name) + r'\b', values['text'], re.I) for name in (project['name'], project['old_name'])):
                    topic = project['prid']
                    break
        return Record(id=values[column], source=source, text=text, date=date.fromisoformat(stamp[:10]) if stamp else None,
                      author=person['name'] if person else None, author_role=ROLES.get(person['role'], 'engineer') if person else None,
                      kind=table, topic=topic)

    def search(self, source: str, query: str, k: int) -> list[Record]:
        if source not in TABLES or k <= 0:
            return []
        words = re.findall(r'\w+', query, re.UNICODE)
        # OR lets natural-language questions match their salient names without
        # requiring every stopword. Quoting prevents FTS query syntax injection.
        if not words:
            return []
        match = ' OR '.join('"' + w + '"' for w in words)
        table, _ = TABLES[source]
        with self.connect() as db:
            rows = db.execute(f'SELECT t.* FROM {table}_fts f JOIN {table} t ON t.id=f.rowid WHERE {table}_fts MATCH ? ORDER BY bm25({table}_fts), t.id LIMIT ?', (match, k)).fetchall()
            return [self.render(db, source, row) for row in rows]
