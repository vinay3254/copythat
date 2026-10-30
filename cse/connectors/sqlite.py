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



_GENERIC = set("what which who whom whose when where why how is are was were be the a an of in on for to and or this that these those "
               "with from by at as it its value values default latest current every each list documented version versions slice "
               "oldest newest new old does did do give tell me please about".split())


def rerank(records, query):
    """BM25 alone lets common words outweigh the one distinctive name in a question ("acks", "lz4",
    "KIP-157"). Re-rank so records whose id or title contains the question's distinctive words come
    first, more matched words first, keeping BM25 order within ties."""
    words = {w for w in re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", query.lower()) if w not in _GENERIC and len(w) > 1}
    if not words:
        return records

    def name_hits(r):
        head = (r.id + " " + r.text[:120]).lower()
        return sum(1 for w in words if w in head)

    return [r for _, r in sorted(enumerate(records), key=lambda p: (-name_hits(p[1]), p[0]))]

class Records(Mapping[str, Record]):
    def __init__(self, connector):
        self.connector = connector

    def __getitem__(self, key: str) -> Record:
        with self.connector.connect() as db:
            for source, (table, column) in self.connector.tables.items():
                row = db.execute(f'SELECT * FROM {table} WHERE {column}=?', (key,)).fetchone()
                if row:
                    return self.connector.render(db, source, row)
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        with self.connector.connect() as db:
            for table, column in self.connector.tables.values():
                for row in db.execute(f'SELECT {column} FROM {table} ORDER BY rowid'):
                    yield row[0]

    def __len__(self) -> int:
        with self.connector.connect() as db:
            return sum(db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t, _ in self.connector.tables.values())


class SQLiteConnector:
    def __init__(self, path: Path = Path('data/company.db')):
        self.path = Path(path).resolve()
        self.data_dir = self.path.with_suffix('')
        with self.connect() as db:
            present = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.kafka = 'kips' in present
        self.tables = {s: pair for s, pair in {**TABLES, 'kips': ('kips', 'kip'),
                       'ticket_comments': ('ticket_comments', 'cid')}.items() if pair[0] in present}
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
        if self.kafka:
            descriptions.update({
                'people': ('Public contributor activity in the downloaded Kafka records; activity-derived roles, not ASF membership.', .8),
                'docs': ('Official Kafka configuration defaults by version and client/server type, and upgrade notes. Older versions remain for comparison.', .95),
                'tickets': ('Kafka JIRA issues: bugs, resolutions, fix versions and assignments.', .9),
                'conversations': ('Kafka public developer mailing-list discussions and votes; proposals may differ from adopted decisions.', .4),
                'kips': ('Official Kafka Improvement Proposals: feature motivation, proposed changes, recorded status and target release.', .95),
                'ticket_comments': ('Discussion and investigation on Kafka JIRA issues; confirm against resolutions.', .6),
            })
        return [Source(name=n, description=d, authority_prior=p) for n, (d, p) in descriptions.items() if n in self.tables]

    def render(self, db, source, row) -> Record:
        table, column = self.tables[source]
        values = dict(row)
        if self.kafka:
            pid = values.get('author_pid') or values.get('assignee_pid') or values.get('reporter_pid') or values.get('pid')
            person = db.execute('SELECT * FROM people WHERE pid=?', (pid,)).fetchone() if pid else None
            text = '; '.join(f'{k}: {v}' for k, v in values.items() if v is not None)
            if person:
                text += f"; contributor: {person['name']} ({person['display_role']})"
            stamp = next((values[k] for k in ('updated', 'resolved', 'created', 'ts', 'last_seen') if values.get(k)), None)
            return Record(id=values[column], source=source, text=text,
                          date=date.fromisoformat(stamp[:10]) if stamp else None,
                          author=person['name'] if person else None,
                          author_role=person['display_role'] if person else 'lead_engineer',
                          kind=table, topic=values.get('topic') or values.get('pid'))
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
        if source not in self.tables or k <= 0:
            return []
        words = re.findall(r'\w+', query, re.UNICODE)
        # OR lets natural-language questions match their salient names without
        # requiring every stopword. Quoting prevents FTS query syntax injection.
        if not words:
            return []
        match = ' OR '.join('"' + w + '"' for w in words)
        table, _ = self.tables[source]
        with self.connect() as db:
            rows = db.execute(f'SELECT t.* FROM {table}_fts f JOIN {table} t ON t.rowid=f.rowid WHERE {table}_fts MATCH ? ORDER BY bm25({table}_fts), t.rowid LIMIT ?', (match, max(k * 10, 40))).fetchall()
            records = [self.render(db, source, row) for row in rows]
        return rerank(records, query)[:k]
