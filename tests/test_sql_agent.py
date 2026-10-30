import pytest
from cse.config import Settings
from cse.connectors.sqlite import SQLiteConnector


class Chat:
    cost_usd = 0
    last_error = ''
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.messages = []
    def chat(self, messages, max_tokens):
        self.messages.append(list(messages))
        return next(self.replies, 'SQL: SELECT pid FROM people')


def agent(tmp_path, *replies):
    from cse.sql_agent import SQLAgent
    return SQLAgent(SQLiteConnector(), Chat(*replies), Settings(trace_dir=tmp_path))


def test_select_and_citations(tmp_path):
    a = agent(tmp_path, 'SQL: SELECT pid,name FROM people WHERE id=1', 'ANSWER: Priya Sharma [P-0001] [T-99999]')
    r, t = a.run('Who?', 2)
    assert r.action == 'answered' and r.citations == ['P-0001']
    assert 'T-99999' not in r.answer
    assert r.calls_used == 1 and len(t.of_type('sql')[0]['rows']) == 1
    assert 'CREATE TABLE people' in a.llm.messages[0][0]['content']
    assert 'P-0001' in a.llm.messages[1][-1]['content']


@pytest.mark.parametrize('query', ['DELETE FROM people', 'DROP TABLE people', 'PRAGMA user_version=2', "ATTACH DATABASE ':memory:' AS x", 'SELECT pid FROM people; DELETE FROM people', 'SELECT * FROM pragma_table_info(\'people\')', 'SELECT load_extension(\'bad\')'])
def test_rejects_unsafe_sql(tmp_path, query):
    r, t = agent(tmp_path, 'SQL: ' + query).run('q', 1)
    assert t.of_type('sql')[0]['error']
    assert r.calls_used == 1 and r.action == 'withheld'
    assert len(SQLiteConnector().records) == 16080


def test_budget_and_bounds(tmp_path):
    a = agent(tmp_path, "SQL: SELECT pid, printf('%03000d',id) AS big FROM people")
    r, t = a.run('q', 2)
    assert r.calls_used == 2
    assert len(t.of_type('sql')) == 2
    assert len(t.of_type('sql')[0]['rows']) == 50
    assert len(t.of_type('sql')[0]['rows'][0]['big']) <= 1000
    assert agent(tmp_path).run('q', 0)[0].calls_used == 0


def test_cannot_cite_schema_sample_or_nonexistent_id(tmp_path):
    r, _ = agent(tmp_path, "SQL: SELECT 'T-99999' AS invented", 'ANSWER: yes [T-99999] [P-0001]').run('q', 2)
    assert r.citations == [] and r.action == 'withheld'


def test_query_timeout(tmp_path):
    a = agent(tmp_path)
    a.timeout_s = .001
    out = a.execute('SELECT count(*) FROM people a, people b, people c, people d')
    assert out['error'] and out['ms'] < 1500


def test_insufficient_evidence_and_client_failure(tmp_path):
    assert agent(tmp_path, 'ANSWER: insufficient evidence').run('q', 2)[0].action == 'withheld'
    assert agent(tmp_path, '').run('q', 2)[0].action == 'withheld'


def test_fenced_sql_reply(tmp_path):
    r, t = agent(tmp_path, "SQL: ```sql\nSELECT pid, name FROM people WHERE id=1;\n```", 'ANSWER: Priya [P-0001]').run('q', 2)
    assert r.action == 'answered'
    assert t.of_type('sql')[0]['error'] is None


def test_fts_select_is_allowed(tmp_path):
    a = agent(tmp_path)
    out = a.execute("SELECT t.tid FROM tickets_fts f JOIN tickets t ON t.id=f.rowid WHERE tickets_fts MATCH 'Orion' LIMIT 2")
    assert out['error'] is None and len(out['rows']) == 2


def test_aliased_citation_id(tmp_path):
    r, _ = agent(tmp_path, 'SQL: SELECT tid AS ticket_id,body FROM tickets WHERE id=1', 'ANSWER: 45 seconds [T-00001]').run('q', 2)
    assert r.action == 'answered' and r.citations == ['T-00001']
