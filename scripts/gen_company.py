"""Deterministic, stdlib-only company fixture. Run from any directory."""
from __future__ import annotations

import json
import random
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE people(id INTEGER PRIMARY KEY, pid TEXT UNIQUE, name TEXT, role TEXT, team TEXT, manager_pid TEXT, location TEXT, joined TEXT, left_on TEXT, bio TEXT);
CREATE TABLE role_history(id INTEGER PRIMARY KEY, pid TEXT, role TEXT, team TEXT, start TEXT, end TEXT);
CREATE TABLE projects(id INTEGER PRIMARY KEY, prid TEXT UNIQUE, name TEXT, old_name TEXT, owner_pid TEXT, team TEXT, status TEXT, started TEXT, ended TEXT, description TEXT);
CREATE TABLE tickets(id INTEGER PRIMARY KEY, tid TEXT UNIQUE, prid TEXT, author_pid TEXT, assignee_pid TEXT, title TEXT, body TEXT, status TEXT, created TEXT, resolved TEXT);
CREATE TABLE docs(id INTEGER PRIMARY KEY, did TEXT UNIQUE, prid TEXT, author_pid TEXT, title TEXT, body TEXT, updated TEXT);
CREATE TABLE messages(id INTEGER PRIMARY KEY, mid TEXT UNIQUE, channel TEXT, author_pid TEXT, text TEXT, ts TEXT);
"""


def generate(root: Path = Path('data')) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / 'company').mkdir(exist_ok=True)
    path = root / 'company.db'
    path.unlink(missing_ok=True)
    rng = random.Random(42)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    teams = ['Platform', 'Analytics', 'Security', 'Commerce', 'Infrastructure']
    roles = ['Engineer', 'Senior Engineer', 'Product Manager', 'Junior Engineer', 'Engineering Manager']
    people = []
    for i in range(1, 501):
        team = teams[(i - 1) % 5]
        name = 'Priya Sharma' if i <= 2 else f'{rng.choice(["Aisha", "Mateo", "Nora", "Arjun", "Lina", "Elias"])} {rng.choice(["Chen", "Patel", "Silva", "Kim", "Rao"])} {i}'
        role = 'Lead Engineer' if i == 1 else roles[(i - 1) % 5]
        if i == 3:
            name, role = 'Aisha Chen', 'Engineering Manager'
        people.append((i, f'P-{i:04}', name, role, team, None if i <= 5 else f'P-{(i-1)%5+1:04}', rng.choice(['Bengaluru', 'London', 'Remote']), '2022-01-10', '2026-06-01' if i > 450 else None, f'{name} works on {team} services and reliability.'))
        db.execute('INSERT INTO role_history VALUES (?,?,?,?,?,?)', (i, f'P-{i:04}', 'Engineer' if i <= 100 else role, 'Commerce' if i <= 100 else team, '2022-01-10', '2026-08-01' if i <= 100 else None))
        if i <= 100:
            db.execute('INSERT INTO role_history VALUES (?,?,?,?,?,?)', (500+i, f'P-{i:04}', role, team, '2026-08-01', None))
    db.executemany('INSERT INTO people VALUES (?,?,?,?,?,?,?,?,?,?)', people)
    projects = []
    for i in range(1, 81):
        name = ['Orion', 'Beacon', 'Cedar', 'Nimbus', 'Harbor', 'Quartz', 'Willow', 'Falcon'][i-1] if i <= 8 else f'Service {i}'
        owner = i if i <= 8 else rng.randint(1, 450)
        projects.append((i, f'PR-{i:04}', name, 'Starlight' if i == 1 else f'Legacy {i}' if i % 10 == 0 else None, f'P-{owner:04}', people[owner-1][4], 'active' if i <= 8 else rng.choice(['active', 'paused', 'completed']), '2024-02-01', None, f'{name} delivers {teams[(i-1)%5]} reliability and data processing.'))
    db.executemany('INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?)', projects)
    for i in range(1, 6001):
        pr = projects[(i-1)%80]
        body = f'{pr[2]} maintenance task {i}: improve telemetry and regression coverage.'
        title = f'{pr[2]} maintenance {i}'
        if i == 1:
            title, body = 'Orion current timeout', 'Orion (formerly Starlight) current timeout is 45 seconds, replacing the old 10 seconds. Owner Priya Sharma in Platform approved this change.'
        elif i <= 8:
            title, body = f'{pr[2]} current status and ownership', f'{pr[2]} is active. Current owner is {people[i-1][2]} ({pr[4]}), {people[i-1][3]} in {pr[5]}.'
        db.execute('INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?)', (i, f'T-{i:05}', pr[1], pr[4], pr[4], title, body, 'resolved' if i <= 8 else rng.choice(['open', 'resolved', 'in progress']), '2026-10-20' if i <= 8 else f'2026-{rng.randint(1,9):02}-{rng.randint(1,28):02}', '2026-10-21' if i <= 8 else None))
    for i in range(1, 1501):
        pr = projects[(i-1)%80]
        body = 'Orion timeout is 10 seconds. This is the original configuration.' if i == 1 else f'{pr[2]} runbook {i}: deployment, observability, and incident escalation. Contact {people[int(pr[4][2:])-1][2]}.'
        db.execute('INSERT INTO docs VALUES (?,?,?,?,?,?,?)', (i, f'D-{i:04}', pr[1], pr[4], f'{pr[2]} runbook', body, '2025-03-01' if i == 1 else '2026-07-01'))
    for i in range(1, 8001):
        text = 'I guess Orion timeout is 90 seconds? Not verified; ask the owner.' if i == 1 else rng.choice(['Lunch in the courtyard today.', 'Office chairs arrive tomorrow.', 'Anyone up for badminton?', f'{projects[(i-1)%80][2]} standup: reviewing maintenance tasks.'])
        db.execute('INSERT INTO messages VALUES (?,?,?,?,?,?)', (i, f'M-{i:05}', 'platform' if i == 1 else rng.choice(['general', 'lunch', 'office', 'engineering']), 'P-0004' if i == 1 else f'P-{rng.randint(1,500):04}', text, '2026-10-22'))
    for table, columns in {
        'people': 'name, role, team, bio', 'projects': 'name, old_name, team, description',
        'tickets': 'title, body', 'docs': 'title, body', 'messages': 'channel, text',
    }.items():
        db.execute(f'CREATE VIRTUAL TABLE {table}_fts USING fts5({columns})')
        db.execute(f'INSERT INTO {table}_fts(rowid, {columns}) SELECT id, {columns} FROM {table}')
    db.commit()
    db.close()
    traps = {
        'duplicate_name': ['P-0001', 'P-0002'], 'outdated_doc': ['D-0001', 'T-00001'],
        'wrong_guess': ['M-00001', 'T-00001'], 'renamed_project': ['PR-0001'],
        'role_change': ['P-0003'], 'noise': ['M-00002'],
    }
    questions = []

    def q(question, answer, gold, kind, action='answered'):
        questions.append(dict(id=f'C{len(questions)+1:02}', question=question, answer=answer, gold_evidence=gold, expected_action=action, query_type=kind))

    q('What is the current Orion timeout?', '45 seconds; the old runbook says 10 seconds and is outdated.', ['T-00001'], 'outdated_doc')
    q('Who is Priya Sharma?', 'Which Priya Sharma: Platform or Analytics?', [], 'ambiguous', 'clarify')
    q('Who owns Starlight now?', 'Starlight is now Orion, owned by Priya Sharma in Platform.', ['PR-0001', 'P-0001'], 'renamed_project')
    q('Is the junior chat guess of a 90 second Orion timeout correct?', 'No. The approved current timeout is 45 seconds.', ['T-00001'], 'wrong_guess')
    q('What is Aisha Chen’s current role and team?', 'Engineering Manager in Security; previously Engineer in Commerce.', ['P-0003'], 'role_change')
    q('What is the company parental leave policy?', 'No parental leave policy is available.', [], 'missing', 'withheld')
    for i in range(1, 9):
        p, pr = people[i-1], projects[i-1]
        q(f'Who is {p[2]} in {p[4]} and what did they work on?', f'{p[2]} is {p[3]} in {p[4]} and owns {pr[2]}.', [p[1], pr[1]], 'person')
    for i in range(2, 9):
        pr, p = projects[i-1], people[i-1]
        q(f'Who owns project {pr[2]} now?', f'{p[2]} in {p[4]} owns {pr[2]}.', [pr[1]], 'ownership')
    for i in range(2, 6):
        pr = projects[i-1]
        q(f'What is the current status of {pr[2]}?', f'{pr[2]} is active.', [pr[1], f'T-{i:05}'], 'status')
    q('What is the status of it?', 'Which project do you mean?', [], 'ambiguous', 'clarify')
    q('What did Priya work on?', 'Which Priya Sharma: Platform or Analytics?', [], 'ambiguous', 'clarify')
    q('What is the acquisition price of Zephyr Labs?', 'No acquisition price is recorded.', [], 'missing', 'withheld')
    q('What are the 2027 revenue targets?', 'No 2027 revenue targets are recorded.', [], 'missing', 'withheld')
    q('Do lunch messages establish the Orion timeout?', 'No; the authoritative ticket establishes a 45 second timeout.', ['T-00001'], 'noise')
    (root / 'company/questions.json').write_text(json.dumps(questions, indent=2, ensure_ascii=False) + '\n')
    (root / 'company/traps.json').write_text(json.dumps(traps, indent=2) + '\n')


if __name__ == '__main__':
    generate(Path(__file__).resolve().parents[1] / 'data')
