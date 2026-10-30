import threading

import pytest

from cse.progress import observe_client, observe_run
from cse.remote.sessions import Sessions


def test_search_activity_records_real_source_results_and_duration():
    class Search:
        def search(self, source, query, k):
            return ['one', 'two']
    events = []
    @observe_run
    def run():
        return observe_client(Search(), 'retrieval').search('tickets', 'secret prompt', 4)
    assert run(progress=lambda kind, data: events.append((kind, data))) == ['one', 'two']
    steps = [data['step'] for kind, data in events if kind == 'activity']
    assert [s['status'] for s in steps] == ['running', 'done']
    assert steps[0]['id'] == steps[1]['id']
    assert steps[0]['name'] == 'Searching tickets'
    assert '2 records' in steps[1]['detail']
    assert steps[1]['duration_s'] >= 0
    assert 'secret prompt' not in str(steps)


def test_failed_operation_never_reports_done():
    class Search:
        def search(self, *args):
            raise RuntimeError('private provider secret')
    events = []
    @observe_run
    def run():
        observe_client(Search(), 'retrieval').search('docs', 'query', 4)
    with pytest.raises(RuntimeError):
        run(progress=lambda kind, data: events.append((kind, data)))
    steps = [data['step'] for kind, data in events if kind == 'activity']
    assert steps[-1]['status'] == 'error'
    assert 'private provider secret' not in str(steps)


def test_activity_persists_live_updates_and_cancelled_status(tmp_path):
    sessions = Sessions(tmp_path)
    sid = sessions.create()['id']
    entered, release = threading.Event(), threading.Event()
    def run(body, progress):
        progress('activity', {'system': 'engine', 'step': {'id': 's1', 'name': 'Searching docs', 'status': 'running', 'started_at': 1, 'detail': ''}})
        entered.set()
        assert release.wait(3)
        progress('stage', {'system': 'engine', 'name': 'Another operation'})
    sessions.submit(sid, {'question': 'test'}, 'laptop', run)
    assert entered.wait(2)
    try:
        assert sessions.snapshot(sid)['messages'][0]['live']['engine']['steps'][0]['status'] == 'running'
        sessions.stop(sid)
    finally:
        release.set()
    from tests.test_remote import wait_until
    wait_until(lambda: sid not in sessions.running)
    saved = Sessions(tmp_path).snapshot(sid)['messages'][0]
    assert saved['live']['engine']['steps'][0]['status'] == 'cancelled'


def test_empty_answer_marks_activity_failed():
    class Model:
        def answer(self, *args):
            return '', []
    events = []
    @observe_run
    def run():
        return observe_client(Model(), 'answer').answer('question', [])
    assert run(progress=lambda kind, data: events.append((kind, data))) == ('', [])
    steps = [data['step'] for kind, data in events if kind == 'activity']
    assert steps[-1]['status'] == 'error'
