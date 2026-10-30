from datetime import date
import threading

from cse.pipeline import Engine, claim_fact_query
from cse.config import Settings
from cse.calibrate import Combiner
from cse.connectors.sqlite import SQLiteConnector
from cse.jev import FakeJev
from cse.llm import FakeLLM


def test_claim_retrieves_authoritative_fact_without_lunch_noise(tmp_path):
    seen=[]
    class Connector(SQLiteConnector):
        def search(self,source,query,k):
            seen.append(query)
            return super().search(source,query,k)
    def rule(name,q):
        if name.startswith(('rel_','dir_')): return {'score':3 if '45 seconds' in q['meta']['text'] else 0}
        if name.startswith('pair_'): return {'choice':'unrelated','probabilities':{'contradict':0}}
        if name.startswith('src_'): return {'noul':.99 if name=='src_tickets' else .01}
        return {'noul':.99 if name=='sufficient' else .01}
    def write(question,evidence,note):
        assert question=='Do lunch messages establish the Orion timeout?'
        assert any(e.record.id=='T-00001' for e in evidence)
        return 'No — the ticket establishes 45 seconds [T-00001].'
    engine=Engine(Connector(),FakeJev(rule),FakeLLM(write),Combiner(),Settings(trace_dir=tmp_path),date(2026,10,30))
    result,trace=engine.run('Do lunch messages establish the Orion timeout?',6)
    assert result.action=='answered' and result.citations==['T-00001']
    assert result.answer.startswith('No') and all('lunch' not in q for q in seen)
    assert trace.of_type('claim_query')
    assert claim_fact_query('Is the junior chat guess of a 90 second Orion timeout correct?')=='a 90 second Orion timeout'
    assert claim_fact_query('What is the Orion timeout?')=='What is the Orion timeout?'


def test_compare_publishes_completion_before_slow_system(tmp_path):
    from cse.web import WebApp
    from cse.types import Result
    from cse.trace import Trace
    web=WebApp(Settings(report_dir=tmp_path),SQLiteConnector(),Combiner(),lambda:None,lambda:None)
    release=threading.Event();completed=threading.Event();events=[]
    class Runner:
        def __init__(self,name): self.name=name
        def run(self,q,budget,progress=None):
            if self.name=='llm_sql': assert release.wait(5)
            trace=Trace(q,self.name)
            return Result(question=q,action='withheld',answer='No evidence',trace_id=trace.id),trace
    web._system=lambda name,adaptive:(Runner(name),None)
    def progress(event,data):
        events.append((event,data))
        if event=='system_done' and data['system']=='engine': completed.set()
    thread=threading.Thread(target=lambda:web.ask('q',mode='compare',progress=progress))
    thread.start()
    try:
        assert completed.wait(3) and thread.is_alive()
        assert not any(e=='system_done' and d['system']=='llm_sql' for e,d in events)
    finally:
        release.set();thread.join(5)
    assert {d['system'] for e,d in events if e=='system_done'}=={'engine','llm_sql','long_context'}


def test_assessment_renders_each_accepted_record_once():
    from cse.conflicts import find_conflicts
    from cse.types import Evidence,Record
    from cse.trace import Trace
    from cse.jev import noul
    records=[Evidence(record=Record(id=f'T-{i}',source='tickets',text=f'unique-content-{i}'),p_support=.8) for i in range(5)]
    jev=FakeJev(lambda name,q: {'noul':.9} if name=='sufficient' else {'choice':'agree','probabilities':{'contradict':0}})
    find_conflicts(jev,'q',records,3,Trace('q'),{'sufficient':noul('enough?')},'\nToday: 2026-10-30',{})
    state=jev.calls[0][0]
    assert all(state.count(f'unique-content-{i}')==1 for i in range(5))


def test_direct_stop_requires_recent_authority_and_unlikely_other_sources(tmp_path):
    from cse.types import Evidence,Record,Source
    engine=Engine(SQLiteConnector(),FakeJev(lambda *a:None),FakeLLM(lambda *a:''),Combiner(),Settings(trace_dir=tmp_path))
    src=Source(name='tickets',description='approved changes')
    docs=Source(name='docs',description='docs')
    e=Evidence(record=Record(id='T-1',source='tickets',text='Approved current value'),directness=3,authority=.85,freshness=.95,p_support=.9)
    assert engine._direct_stop([e],src,[src,docs],{'tickets':.9,'docs':.2},{'tickets'},.95,[])
    assert not engine._direct_stop([e],src,[src,docs],{'tickets':.9,'docs':.7},{'tickets'},.95,[])
    assert not engine._direct_stop([e],docs,[docs,src],{'tickets':.2,'docs':.9},{'docs'},.95,[])
    e.freshness=.1
    assert not engine._direct_stop([e],src,[src,docs],{'tickets':.9,'docs':.2},{'tickets'},.95,[])
