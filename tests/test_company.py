import hashlib
import json
import sqlite3
from pathlib import Path


def test_generation_is_deterministic_and_complete(tmp_path):
    from scripts.gen_company import generate
    a, b = tmp_path / 'a', tmp_path / 'b'
    generate(a)
    generate(b)
    assert (a / 'company.db').read_bytes() == (b / 'company.db').read_bytes()
    assert (a / 'company/questions.json').read_bytes() == (b / 'company/questions.json').read_bytes()
    db = sqlite3.connect(a / 'company.db')
    for table, count in [('people', 500), ('projects', 80), ('tickets', 6000), ('docs', 1500), ('messages', 8000)]:
        assert db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] == count
    assert db.execute("SELECT count(*) FROM people WHERE name='Priya Sharma'").fetchone()[0] == 2
    assert db.execute('SELECT count(*) FROM role_history').fetchone()[0] > 50
    questions = json.loads((a / 'company/questions.json').read_text())
    assert len(questions) == 30
    assert sum(q['expected_action'] == 'clarify' for q in questions) == 3
    assert sum(q['expected_action'] == 'withheld' for q in questions) == 3
    assert {'duplicate_name', 'outdated_doc', 'wrong_guess', 'renamed_project', 'role_change', 'noise'} <= set(json.loads((a / 'company/traps.json').read_text()))
    for table in ['people', 'projects', 'tickets', 'docs', 'messages']:
        assert db.execute(f'SELECT count(*) FROM {table}_fts').fetchone()[0] > 0
    from cse.connectors.sqlite import SQLiteConnector
    records = SQLiteConnector(a / 'company.db').records
    assert all(cid in records for q in questions for cid in q['gold_evidence'])


def test_connector_search_and_lazy_metadata():
    from cse.connectors.sqlite import SQLiteConnector
    c = SQLiteConnector()
    assert {s.name for s in c.sources()} == {'people', 'projects', 'tickets', 'docs', 'conversations'}
    assert not isinstance(c.records, dict)
    assert len(c.records) == 16080
    assert c.records.get('missing') is None
    r = c.records['T-00001']
    assert r.topic == 'PR-0001' and r.author_role == 'lead_engineer'
    assert 'Priya Sharma' in r.text
    assert c.records['D-0001'].topic == r.topic
    assert c.search('tickets', 'What is the current Orion timeout?', 3)[0].id == 'T-00001'
    assert len(c.search('people', 'Priya Sharma', 10)) == 2
    assert c.search('docs', '" OR *; DROP TABLE docs; --', 2) is not None
    assert c.search('unknown', 'hello', 2) == []
    assert c.search('people', '', 2) == []
    with c.connect() as db:
        import pytest
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM people")


def test_record_roles_and_conversation_topics():
    from cse.connectors.sqlite import SQLiteConnector
    from cse.scoring import ROLE_WEIGHT
    c = SQLiteConnector()
    assert c.records['P-0003'].author_role in ROLE_WEIGHT
    assert c.records['M-00001'].author_role == 'intern'
    assert c.records['M-00001'].topic == 'PR-0001'
    assert c.records['M-00002'].topic is not None
