from pathlib import Path
import json
import sqlite3

import pytest

from scripts.build_kafka_db import parse_docs, parse_kip, parse_mail, strip_reply, clean
from cse.connectors.sqlite import SQLiteConnector
from cse.config import Settings
from cse.long_context import LongContext, render_corpus
from tests.test_sql_agent import Chat

FIXTURE = Path('tests/fixtures/kafka')


def test_inert_parsers_and_redaction():
    docs = parse_docs((FIXTURE/'doc.html').read_text(),'2.2','producer-configs')
    assert len(docs)==1 and docs[0]['default_value']=='1'
    assert 'execute' not in docs[0]['description']
    kip = parse_kip((FIXTURE/'kip.html').read_text())
    assert kip['kip']=='KIP-106' and kip['status']=='Accepted' and kip['target_release']=='0.11.0'
    mail = parse_mail((FIXTURE/'mail.eml').read_bytes())
    assert mail['name']=='Example Contributor' and mail['thread_subject']=='[VOTE] KIP-106'
    assert '@' not in str(mail) and 'quoted' not in mail['body'] and 'signature' not in mail['body']
    assert clean('a@b.org')=='[address removed]'
    assert strip_reply('hello\nOn Tuesday someone wrote:\nold')=='hello'


def test_modern_docs_and_upgrade_parser():
    html='<li><h4><a>linger.ms</a></h4><p>Batch delay</p><table><tr><th>Default:</th><td>5</td></tr></table></li>'
    row=parse_docs(html,'4.4','producer-configs')[0]
    assert row['config_name']=='linger.ms' and row['default_value']=='5'
    assert parse_docs('<main><h2>Upgrade</h2><p>'+('Notes. '*30)+'</p></main>','4.4','upgrade')
    assert parse_kip('<title>Index</title>') is None


@pytest.fixture
def kafka(tmp_path):
    from scripts.build_kafka_db import SCHEMA, FTS, insert
    path=tmp_path/'kafka.db'
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        insert(db,'docs',dict(did='D-4.4-producer-configs-acks',version='4.4',section='producer-configs',config_name='acks',default_value='all',description='Acknowledgments',topic='acks'))
        insert(db,'kips',dict(kip='KIP-106',title='Leader election',status='Accepted',body='Disable unclean leader election',topic='KIP-106'))
        for table,cols in FTS.items():
            db.execute(f'CREATE VIRTUAL TABLE {table}_fts USING fts5({",".join(cols)})')
            db.execute(f'INSERT INTO {table}_fts(rowid,{",".join(cols)}) SELECT rowid,{",".join(cols)} FROM {table}')
    return SQLiteConnector(path)


def test_kafka_readonly_connector_schema_and_search(kafka):
    assert {'docs','kips','people','tickets','conversations'} <= {s.name for s in kafka.sources()}
    assert len(kafka.records)==2
    assert kafka.records['KIP-106'].topic=='KIP-106'
    assert kafka.search('kips','leader election',2)[0].id=='KIP-106'
    assert 'default_value: all' in kafka.search('docs','acks',1)[0].text
    from cse.sql_agent import SQLAgent
    a=SQLAgent(kafka,Chat('SQL: SELECT kip,status FROM kips', 'ANSWER: Accepted [KIP-106]'),Settings())
    assert 'CREATE TABLE kips' in a.schema()
    assert a.execute('SELECT kip FROM kips')['error'] is None
    with kafka.connect() as db, pytest.raises(sqlite3.OperationalError): db.execute('DELETE FROM kips')


def test_long_context_one_call_entire_corpus_and_citations(kafka,tmp_path):
    llm=Chat('Accepted [KIP-106] [KIP-999]')
    result,trace=LongContext(kafka,llm,Settings(trace_dir=tmp_path)).run('status?',6)
    assert len(llm.messages)==1
    assert render_corpus(kafka) in llm.messages[0][1]['content']
    assert result.action=='answered' and result.citations==['KIP-106']
    assert 'KIP-999' not in result.answer and result.calls_used==0
    assert trace.of_type('corpus')[0]['records']==2


@pytest.mark.parametrize('reply,action',[('CLARIFY: Which feature?', 'clarify'),('insufficient evidence','withheld'),('', 'withheld'),('invented [KIP-999]','withheld')])
def test_long_context_outcomes(kafka,tmp_path,reply,action):
    result,trace=LongContext(kafka,Chat(reply),Settings(trace_dir=tmp_path)).run('q')
    assert result.action==action
    assert bool(trace.of_type('llm_error')) == (not reply)


def test_demo_slice_gold_and_size():
    if not Path('data/kafka.db').exists() or Path('data/kafka.db').stat().st_size < 100000:
        pytest.skip("data/kafka.db not built from local raw snapshot")
    connector=SQLiteConnector(Path('data/kafka.db'))
    questions=json.loads(Path('data/kafka/questions.json').read_text())
    assert len(questions)==40
    assert 120000 <= len(render_corpus(connector))//4 <= 180000
    assert all(cid in connector.records for q in questions for cid in q['gold_evidence'])
    assert sum(q['expected_action']=='clarify' for q in questions)==5
    assert sum(q['expected_action']=='withheld' for q in questions)==5
    with connector.connect() as db:
        for q in questions:
            if q['query_type']=='counting':
                rows=db.execute(q['verification_sql'],q['verification_params']).fetchall()
                assert str(len(rows))==q['answer'] and [r[0] for r in rows]==q['gold_evidence']
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    from scripts.build_kafka_db import EMAIL
    assert EMAIL.search(render_corpus(connector)) is None


def test_long_context_registered_in_eval_and_web(kafka,tmp_path):
    from cse.eval import build_systems
    from cse.web import WebApp
    from cse.calibrate import Combiner
    from cse.heuristic import HeuristicDecider
    s=Settings(dataset='kafka',trace_dir=tmp_path,report_dir=tmp_path)
    systems=build_systems(['long-context'],kafka,HeuristicDecider(),HeuristicDecider(),Chat('Accepted [KIP-106]'),s)
    assert systems['long-context']('status',6)[0].citations==['KIP-106']
    web=WebApp(s,kafka,Combiner(),HeuristicDecider,lambda:Chat('Accepted [KIP-106]'))
    assert web.ask('status',mode='long_context')['mode']=='long_context'
    assert web.meta()['record_count']==2


def test_dataset_switch_preserves_original_app(tmp_path):
    from cse.web import WebApp
    from cse.calibrate import Combiner
    from cse.heuristic import HeuristicDecider
    web=WebApp(Settings(dataset='company',report_dir=tmp_path),SQLiteConnector(),Combiner(),HeuristicDecider,lambda:Chat())
    kafka=web.for_dataset('kafka')
    assert kafka.settings.dataset=='kafka' and web.settings.dataset=='company'
    assert any(s.name=='kips' for s in kafka.connector.sources())
    with pytest.raises(ValueError): web.for_dataset('../../private')


def test_full_builder_parses_small_local_snapshot(tmp_path):
    from scripts.build_kafka_db import build
    raw=tmp_path/'raw'
    for directory in ('docs','kips','mail','jira'): (raw/directory).mkdir(parents=True)
    (raw/'docs/22-producer-configs.html').write_bytes((FIXTURE/'doc.html').read_bytes())
    (raw/'kips/proposal.html').write_bytes((FIXTURE/'kip.html').read_bytes())
    (raw/'mail/2026-01.mbox').write_bytes(b'From sender Thu Jan 1 10:00:00 2026\n'+(FIXTURE/'mail.eml').read_bytes())
    issue=dict(key='KAFKA-12345',fields=dict(summary='acks default',description='Report private@example.org',created='2026-01-01',updated='2026-01-02',reporter={'displayName':'Example Contributor'},assignee={'displayName':'Resolver'},status={'name':'Resolved'},resolution={'name':'Fixed'},fixVersions=[{'name':'4.4'}],comment={'comments':[{'id':'123','body':'Checked acks','author':{'displayName':'Resolver'},'created':'2026-01-02'}]}))
    (raw/'jira/page.json').write_text(json.dumps({'issues':[issue]}))
    out=tmp_path/'full.db';stats=build(raw,out)
    assert stats['counts']==dict(people=2,tickets=1,ticket_comments=1,messages=1,docs=1,kips=1)
    conn=SQLiteConnector(out)
    assert conn.records['KAFKA-12345'].topic=='acks'
    assert '[address removed]' in conn.records['KAFKA-12345'].text
    assert conn.records['C-123'].source=='ticket_comments'
    assert conn.search('conversations','vote',1)


def test_kafka_sql_validates_nonnumeric_ids(kafka,tmp_path):
    from cse.sql_agent import SQLAgent
    agent=SQLAgent(kafka,Chat('SQL: SELECT did,default_value FROM docs', 'ANSWER: all [D-4.4-producer-configs-acks] [D-invented]'),Settings(trace_dir=tmp_path))
    result,_=agent.run('acks?',2)
    assert result.action=='answered' and result.citations==['D-4.4-producer-configs-acks']
    assert 'D-invented' not in result.answer


def test_dataset_cache_keeps_feedback_reachable(tmp_path):
    from cse.web import WebApp
    from cse.calibrate import Combiner
    from cse.heuristic import HeuristicDecider
    from cse.trace import Trace
    from cse.types import Result
    web=WebApp(Settings(dataset='company',report_dir=tmp_path),SQLiteConnector(),Combiner(),HeuristicDecider,lambda:Chat())
    child=web.for_dataset('kafka')
    assert web.for_dataset('kafka') is child
    trace=Trace('q')
    child._response('engine',Result(question='q',action='withheld',answer='none',trace_id=trace.id),trace,False)
    assert web.feedback(trace.id,True)['ok']
