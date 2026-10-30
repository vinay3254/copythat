import datetime as dt
import stat

import pytest

from cse.memory import MemoryStore, MemoryConnector, capture_text
from cse.connectors.mock import MockConnector
from cse.types import Record, Result


@pytest.fixture
def store(tmp_path):
    return MemoryStore(tmp_path / 'memory.db')


@pytest.mark.parametrize('message,expected', [
    ('Remember Priya means Priya Sharma in Platform', 'Priya means Priya Sharma in Platform'),
    ('NOTE THAT: I prefer short answers', 'I prefer short answers'),
    ('from now on, use metric units', 'use metric units'),
    ('remembering something', None), ('please remember this', None), ('Remember', None),
])
def test_capture(message, expected):
    assert capture_text(message) == expected


def test_crud_search_and_permissions(store):
    first = store.add('Priya is in Platform', pinned=True)
    assert first['id'] == 'MEM-1'
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert store.search('Priya " OR *', 4)[0].id == first['id']
    store.update(first['id'], text='Priya is in Security', pinned=False)
    assert store.search('Security', 4)[0].text == 'Priya is in Security'
    assert not store.search('Platform', 4)
    assert not store.list()[0]['pinned']
    store.delete(first['id'])
    assert not store.list()
    second = store.add('Another fact', source='auto')
    assert second['id'] != first['id']
    store.clear()
    assert not store.list()
    assert not store.search('Another', 4)


def test_validation_and_persistence(store):
    for text in ('', '   ', None, 'x' * 20001):
        with pytest.raises(ValueError):
            store.add(text)
    with pytest.raises(ValueError):
        store.add('fact', source='bot')
    with pytest.raises(KeyError):
        store.update('MEM-999', text='missing')
    store.add('Persist me')
    store.set_settings(enabled=False, answer_reuse=False)
    reopened = MemoryStore(store.path)
    assert reopened.list()[0]['text'] == 'Persist me'
    assert reopened.settings() == {'enabled': False, 'answer_reuse': False}
    with pytest.raises(ValueError):
        store.set_settings(enabled='false')


def test_connector_is_dynamic_and_delegates(store):
    inner = MockConnector()
    conn = MemoryConnector(inner, store)
    assert 'memory' not in {s.name for s in conn.sources()}
    fact = store.add('login timeout is 45 seconds')
    source = next(s for s in conn.sources() if s.name == 'memory')
    assert source.authority_prior == .95
    assert source.description == 'Facts and preferences the user asked CopyThat to remember'
    assert conn.records[fact['id']].date == dt.date.today()
    assert conn.search('memory', 'login', 3)[0].id == fact['id']
    assert conn.search('tickets', 'login', 3) == inner.search('tickets', 'login', 3)
    store.set_settings(enabled=False)
    assert 'memory' not in {s.name for s in conn.sources()}
    assert not conn.search('memory', 'login', 3)
    assert fact['id'] not in conn.records


class LiveConnector:
    def __init__(self):
        self.records = {'T-1': Record(id='T-1', source='tickets', text='Orion timeout is 45 seconds',
                                    date=dt.date(2026, 1, 1), topic='orion_timeout')}
    def sources(self):
        from cse.types import Source
        return [Source(name='tickets', description='Tickets')]
    def search(self, source, query, k):
        return list(self.records.values())[:k]


def save_answer(store, conn, dataset='company', action='answered'):
    result = Result(question='What is the Orion timeout?', action=action,
                    answer='45 seconds [T-1]', citations=['T-1'])
    store.save_answer(result, dataset, conn)
    return result


def test_answer_reuse_exact_near_duplicate_and_dataset(store):
    conn = LiveConnector()
    save_answer(store, conn)
    hit, reason = store.reuse('what is the Orion timeout?!', 'company', conn)
    assert hit['answer'] == '45 seconds [T-1]' and reason == 'validated'
    assert store.reuse('What is the Orion timeout?', 'kafka', conn)[0] is None
    assert store.reuse('What is the Orion timeout tomorrow?', 'company', conn)[0] is None


@pytest.mark.parametrize('change,reason', [('delete', 'cited_record_missing'), ('edit', 'cited_record_changed'),
                                         ('new', 'newer_topic_record')])
def test_reuse_refuses_stale_evidence(store, change, reason):
    conn = LiveConnector()
    save_answer(store, conn)
    if change == 'delete':
        conn.records.clear()
    elif change == 'edit':
        conn.records['T-1'] = conn.records['T-1'].model_copy(update={'text': 'Timeout is 60 seconds'})
    else:
        conn.records['T-2'] = Record(id='T-2', source='tickets', text='Timeout now 60 seconds',
                                    date=dt.date.today(), topic='orion_timeout')
    assert store.reuse('What is the Orion timeout?', 'company', conn) == (None, reason)


@pytest.mark.parametrize('action', ['clarify', 'withheld', 'answered_with_conflict'])
def test_never_reuse_unsafe_results(store, action):
    conn = LiveConnector()
    save_answer(store, conn, action=action)
    assert store.reuse('What is the Orion timeout?', 'company', conn)[0] is None


def test_reuse_disabled_clear_and_connector_failure(store):
    conn = LiveConnector()
    save_answer(store, conn)
    store.set_settings(answer_reuse=False)
    assert store.reuse('What is the Orion timeout?', 'company', conn) == (None, 'disabled')
    store.set_settings(answer_reuse=True)
    conn.search = lambda *a: (_ for _ in ()).throw(RuntimeError('offline'))
    assert store.reuse('What is the Orion timeout?', 'company', conn)[0] is None
    store.clear()
    assert store.reuse('What is the Orion timeout?', 'company', LiveConnector())[0] is None


def memory_engine(store, tmp_path, amb=.1, under=.1):
    from cse.pipeline import Engine
    from cse.jev import FakeJev
    from cse.llm import FakeLLM
    from cse.config import Settings
    from cse.calibrate import Combiner
    from tests.test_pipeline import make_jev, cite_all
    base = make_jev(amb=amb, under=under)
    def rules(name, q):
        if name == 'memory_disambiguates':
            return {'type': 'noul', 'noul': .99}
        if name == 'src_memory':
            return {'type': 'noul', 'noul': .99}
        # With an explicit identity in the query the duplicate name is resolved.
        if name in ('ambiguous', 'underspecified') and 'Priya Sharma' in q.get('meta', {}).get('query', ''):
            return {'type': 'noul', 'noul': .01}
        return base.rules(name, q)
    return Engine(MemoryConnector(MockConnector(), store), FakeJev(rules), FakeLLM(cite_all), Combiner(),
                  Settings(trace_dir=tmp_path / 'traces', report_dir=tmp_path, dataset='mock'))


def test_pipeline_capture_without_models_or_retrieval(store, tmp_path):
    eng = memory_engine(store, tmp_path)
    eng.jev.decide = lambda *a: pytest.fail('capture called decider')
    result, trace = eng.run('Remember: Priya means Priya Sharma in Platform')
    assert result.action == 'answered' and 'Remembered' in result.answer
    assert result.calls_used == 0 and result.usage.total_tokens == 0
    assert store.list()[0]['text'] == 'Priya means Priya Sharma in Platform'
    assert not trace.of_type('retrieve')


def test_memory_resolves_duplicate_name(store, tmp_path):
    eng = memory_engine(store, tmp_path, amb=.95, under=.95)
    assert eng.run('Who is Priya?')[0].action == 'clarify'
    item = store.add('Priya means Priya Sharma in Platform')
    result, trace = eng.run('Who is Priya?')
    assert result.action == 'answered'
    assert item['id'] in result.citations and f"[{item['id']}]" in result.answer
    assert trace.of_type('memory_context')


def test_pipeline_reuse_near_zero_tokens_and_trace(store, tmp_path):
    eng = memory_engine(store, tmp_path)
    q = 'What is the current login session timeout?'
    first, trace = eng.run(q)
    assert first.action == 'answered' and trace.of_type('memory_miss')
    eng.jev.decide = lambda *a: pytest.fail('reuse called decider')
    result, trace = eng.run(q)
    assert result.answer == first.answer
    assert result.usage.total_tokens == 0
    assert result.memory_checked and result.explanation.startswith('From memory · checked ')
    assert trace.of_type('memory_hit')


def test_pipeline_settings_off(store, tmp_path):
    eng = memory_engine(store, tmp_path)
    store.set_settings(enabled=False)
    result, trace = eng.run('Remember: I prefer short answers')
    assert not store.list()
    assert 'disabled' in result.answer.lower() and result.calls_used == 0
    eng.run('What is the current login session timeout?')
    assert store.db.execute('SELECT count(*) FROM answers').fetchone()[0] == 0


from tests.test_web import server, company_app, _get, _post
import json
import urllib.error


def test_memory_api_crud_search_settings(server):
    assert json.loads(_get(server + '/api/memory')[1])['memories'] == []
    item = _post(server + '/api/memory', {'text': 'Priya means Priya Sharma'})['memory']
    _post(server + '/api/memory', {'id': item['id'], 'text': 'Priya is in Platform', 'pinned': True})
    data = json.loads(_get(server + '/api/memory?q=Platform')[1])
    assert data['memories'][0]['pinned']
    assert json.loads(_get(server + '/api/memory?q=Finance')[1])['memories'] == []
    _post(server + '/api/memory/settings', {'enabled': False, 'answer_reuse': False})
    assert json.loads(_get(server + '/api/memory')[1])['settings'] == {'enabled': False, 'answer_reuse': False}
    _post(server + '/api/memory/delete', {'id': item['id']})
    assert not json.loads(_get(server + '/api/memory')[1])['memories']
    _post(server + '/api/memory', {'text': 'Another fact'})
    _post(server + '/api/memory/clear', {})
    assert not json.loads(_get(server + '/api/memory')[1])['memories']


@pytest.mark.parametrize('path,body', [('/api/memory', {'text': ''}), ('/api/memory', {'text': 3}),
    ('/api/memory/settings', {'enabled': 'false'}), ('/api/memory/delete', {'id': '../file'}),
    ('/api/memory', {'text': 'ok', 'pinned': 'yes'})])
def test_memory_api_validation(server, path, body):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(server + path, body)
    assert exc.value.code == 400


@pytest.mark.parametrize('mode', ['engine', 'long_context', 'llm_sql', 'compare'])
def test_web_capture_all_modes(company_app, mode):
    result = company_app.ask('Remember: I prefer metric units', mode=mode)
    results = result.values() if mode == 'compare' else [result]
    assert all(r['result']['remembered'] and not r['result']['calls_used'] for r in results)
    assert len(company_app.memory.list()) == 1


def test_store_shared_across_datasets(company_app):
    child = company_app.for_dataset('mock')
    company_app.memory.add('One shared fact')
    assert child.memory is company_app.memory
    assert child.memory.list()[0]['text'] == 'One shared fact'


from tests.test_remote import remote_server, pair


@pytest.mark.parametrize('operation', ['delete', 'clear'])
def test_remote_memory_delete_clear_require_exact_approval(remote_server, operation):
    app, _, request = remote_server
    _, token = pair(app.pairing)
    assert request('/api/memory', remote=True)[0] == 401
    status, data, _ = request('/api/memory', {'text': 'remote fact'}, token=token, remote=True)
    assert status == 200
    mid = data['memory']['id']
    assert request('/api/memory', token=token, remote=True)[1]['memories'][0]['id'] == mid
    body = {'id': mid} if operation == 'delete' else {}
    path = '/api/memory/' + operation
    status, data, _ = request(path, body, token=token, remote=True)
    assert status == 202 and app.memory.list()
    aid = data['approval_required']['id']
    request('/api/remote/approvals/' + aid, {'choice': 'once'})
    assert request(path, {**body, 'approval_id': aid}, token=token, remote=True)[0] == 200
    assert not app.memory.list()
    assert request(path, {**body, 'approval_id': aid}, token=token, remote=True)[0] == 403


def test_memory_authority_is_point_95(store):
    from cse.scoring import authority
    item = store.add('Use metric units')
    connector = MemoryConnector(MockConnector(), store)
    source = next(s for s in connector.sources() if s.name == 'memory')
    assert authority(connector.records[item['id']], source) == .95


def test_long_question_near_duplicate_overlap(store):
    conn = LiveConnector()
    original = 'What is the current configured Orion service request timeout value for production HTTP clients connecting through the upstream gateway?'
    result = Result(question=original, action='answered', answer='45 seconds [T-1]', citations=['T-1'])
    store.save_answer(result, 'company', conn)
    hit, _ = store.reuse(original.replace('current', 'present'), 'company', conn)
    assert hit is not None


def test_pipeline_answer_modes_do_not_share_reuse(store, tmp_path):
    eng = memory_engine(store, tmp_path)
    q = 'What is the current login session timeout?'
    eng.run(q)
    eng.name = 'B1'
    _, trace = eng.run(q)
    assert not trace.of_type('memory_hit')
    assert trace.of_type('memory_miss')


def test_answer_metadata_retained_when_freshness_cannot_be_certified(store):
    conn = LiveConnector()
    conn.search = lambda *args: (_ for _ in ()).throw(RuntimeError('offline'))
    save_answer(store, conn)
    row = store.db.execute('SELECT * FROM answers').fetchone()
    assert row is not None
    assert json.loads(row['payload'])['citations'] == ['T-1']
    assert store.reuse('What is the Orion timeout?', 'company', conn)[0] is None


def test_edit_during_answer_generation_prevents_reuse(store, tmp_path):
    eng = memory_engine(store, tmp_path)
    mid = store.add('login timeout is 45 seconds')['id']
    original = eng.llm.answer
    def changing_answer(*args):
        result = original(*args)
        store.update(mid, text='login timeout is 60 seconds')
        return result
    eng.llm.answer = changing_answer
    q = 'What is the current login session timeout?'
    first, _ = eng.run(q)
    assert first.action == 'answered'
    _, trace = eng.run(q)
    assert not trace.of_type('memory_hit')


@pytest.mark.parametrize('mode', ['llm_sql', 'long_context'])
def test_sqlite_modes_receive_and_cite_memories(company_app, mode):
    company_app.settings.long_context_max_tokens = 100000000
    mid = company_app.memory.add('My unique codename is Periwinkle')['id']
    class MemoryChat:
        def chat(self, messages, max_tokens):
            assert 'My unique codename is Periwinkle' in messages[1]['content']
            return ('ANSWER: ' if mode == 'llm_sql' else '') + f'Periwinkle [{mid}]'
    company_app.make_llm = MemoryChat
    out = company_app.ask('What is my unique codename?', mode=mode)
    assert out['result']['action'] == 'answered'
    assert mid in out['result']['citations']
    company_app.memory.set_settings(enabled=False)
    class OffChat:
        def chat(self, messages, max_tokens):
            assert 'My unique codename is Periwinkle' not in messages[1]['content']
            return ('ANSWER: ' if mode == 'llm_sql' else '') + f'Periwinkle [{mid}]'
    company_app.make_llm = OffChat
    assert company_app.ask('What is my unique codename?', mode=mode)['result']['action'] == 'withheld'
