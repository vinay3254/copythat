"""Parse inert Apache source files into SQLite/FTS and verified practice questions.

Only the standard library is needed. No network is used during a build.
"""
from __future__ import annotations
import argparse
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from collections import Counter
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import mailbox
from pathlib import Path
import re
import sqlite3
import time

EMAIL = re.compile(r'[\w.!#$%&\'*+/=?^`{|}~-]+@[\w.-]+\.[A-Za-z]{2,}')

def clean(value):
    return EMAIL.sub('[address removed]', str(value or '')).strip()

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'):
            self.hidden += 1
        if tag in ('p','br','div','tr','li','h1','h2','h3','h4','th','td'):
            self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script','style'):
            self.hidden = max(0, self.hidden - 1)
        if tag in ('p','div','tr','li','h1','h2','h3','h4'):
            self.parts.append('\n')
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def plain(html):
    p = Text()
    p.feed(html)
    return clean('\n'.join(' '.join(s.split()) for s in ''.join(p.parts).splitlines() if s.strip()))

def parse_docs(html, version, section):
    """Support both old generated tables (2.x) and newer config-list entries."""
    rows = []
    if section == 'upgrade':
        main = re.search(r'<(?:article|main)\b[^>]*>([\s\S]*?)</(?:article|main)>', html, re.I)
        body = plain(main[1] if main else html)
        # Split by headings to keep records bounded and independently citeable.
        blocks = re.split(r'(?=<h[1-4]\b)', main[1] if main else html, flags=re.I)
        for i, block in enumerate(blocks):
            text = plain(block)
            if len(text) > 100:
                rows.append(dict(did=f'D-{version}-upgrade-{i}', version=version, section=section, config_name=None,
                                 default_value=None, description=text, valid_values='', importance='', type=''))
        return rows
    blocks = re.split(r'<li>\s*<h4\b', html, flags=re.I)[1:]
    for block in blocks:
        name = re.search(r'>([^<>]+)</a>\s*</h4>', block, re.I)
        if not name:
            continue
        name = plain(name[1])
        props = {}
        for tr in re.findall(r'<tr\b[^>]*>([\s\S]*?)</tr>', block, re.I):
            cells = re.findall(r'<t[hd]\b[^>]*>([\s\S]*?)</t[hd]>', tr, re.I)
            if len(cells) >= 2:
                props[plain(cells[0]).rstrip(':').lower()] = plain(cells[1])
        description = plain(re.split(r'<table\b', block, flags=re.I)[0].split('</h4>',1)[-1])
        rows.append(dict(config_name=name, description=description, type=props.get('type',''), default_value=props.get('default',''), valid_values=props.get('valid values',''), importance=props.get('importance','')))
    if not rows:
        for tr in re.findall(r'<tr\b[^>]*>([\s\S]*?)</tr>', html, re.I):
            cells = [plain(c) for c in re.findall(r'<td\b[^>]*>([\s\S]*?)</td>', tr, re.I)]
            if len(cells) >= 6 and re.fullmatch(r'[a-z][a-z0-9_.]+',cells[0]):
                rows.append(dict(zip(('config_name','description','type','default_value','valid_values','importance'), cells[:6])))
    for r in rows:
        r.update(did=f'D-{version}-{section}-{r["config_name"]}', version=version, section=section)
    return rows

def parse_kip(html):
    title_match = re.search(r'<title[^>]*>([\s\S]*?)</title>', html, re.I)
    title = plain(title_match[1]) if title_match else ''
    ident = re.search(r'KIP[- :]*(\d+)',title, re.I)
    if not ident:
        return None
    title = re.split(r' - Apache Kafka| - Apache Software',title)[0]
    content = re.search(r'<div\b[^>]*id=[\"\']main-content[\"\'][^>]*>([\s\S]*)',html,re.I)
    body = plain(content[1] if content else html)
    body = re.split(r'\n(?:Attachments|Comments|Powered by Atlassian)',body)[0]
    status = re.search(r'Current (?:state|status)\s*:?\s*(Accepted|Adopted|Discarded|Rejected|Under Discussion|Voting|In Progress|Superseded)',body,re.I)
    release = re.search(r'(?:Target [Rr]elease|[Rr]elease)\s*:?\s*(\d+\.\d+(?:\.\d+)?)',body)
    summary = re.search(r'\nMotivation\n([\s\S]*?)(?:\n(?:Public Interfaces|Proposed Changes|Goals)\n|$)',body)
    return dict(kip='KIP-'+ident[1], title=title, status=status[1].title() if status else 'Unknown', target_release=release[1] if release else '', summary=(summary[1] if summary else body)[:4000], body=body)

def strip_reply(text):
    lines = []
    for line in text.splitlines():
        if re.match(r'^\s*(?:On .{3,}wrote:|[-_]{2,}\s*$|Sent from my |From: .+|Le .+écrit\s*:)',line):
            break
        if line.lstrip().startswith('>'):
            continue
        lines.append(line)
    return clean('\n'.join(lines))

def parse_mail(raw):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    name, _ = parseaddr(str(msg.get('From','')))
    # Never use an email address as the fallback display name.
    name = clean(name) or 'Unknown sender'
    part = msg.get_body(preferencelist=('plain','html')) if msg.is_multipart() else msg
    if part is None or part.get_content_type() not in ('text/plain','text/html'):
        return None
    try:
        text = part.get_content()
        if isinstance(text, bytes):
            text = text.decode('utf-8',errors='replace')
    except (LookupError, UnicodeError):
        text = (part.get_payload(decode=True) or b'').decode('utf-8',errors='replace')
    text = plain(text) if part.get_content_type() == 'text/html' else text
    try:
        stamp = parsedate_to_datetime(str(msg.get('Date',''))).astimezone(timezone.utc).isoformat()
    except (ValueError,TypeError,OverflowError):
        stamp = None
    mid = str(msg.get('Message-ID','')) or hashlib.sha256(raw).hexdigest()
    subject = clean(str(msg.get('Subject','')))
    subject = re.sub(r'^(?:(?:Re|Fwd?)\s*:\s*)+','',subject,flags=re.I)
    return dict(mid='M-'+hashlib.sha256(mid.encode()).hexdigest()[:24], thread_subject=subject, name=name, body=strip_reply(text), ts=stamp)

SCHEMA = '''
CREATE TABLE people(pid TEXT PRIMARY KEY, name TEXT, display_role TEXT, first_seen TEXT, last_seen TEXT, n_tickets INTEGER, n_messages INTEGER);
CREATE TABLE tickets(tid TEXT PRIMARY KEY, title TEXT, body TEXT, status TEXT, resolution TEXT, priority TEXT, type TEXT, components TEXT, fix_versions TEXT, affects_versions TEXT, created TEXT, updated TEXT, resolved TEXT, reporter_pid TEXT REFERENCES people(pid), assignee_pid TEXT REFERENCES people(pid), topic TEXT);
CREATE TABLE ticket_comments(cid TEXT PRIMARY KEY, tid TEXT REFERENCES tickets(tid), author_pid TEXT REFERENCES people(pid), body TEXT, created TEXT, topic TEXT);
CREATE TABLE messages(mid TEXT PRIMARY KEY, thread_subject TEXT, author_pid TEXT REFERENCES people(pid), body TEXT, ts TEXT, topic TEXT);
CREATE TABLE docs(did TEXT PRIMARY KEY, version TEXT, section TEXT, config_name TEXT, default_value TEXT, description TEXT, valid_values TEXT, importance TEXT, type TEXT, topic TEXT);
CREATE TABLE kips(kip TEXT PRIMARY KEY, title TEXT, status TEXT, target_release TEXT, summary TEXT, body TEXT, topic TEXT);
'''
FTS = {'people':('name','display_role'), 'tickets':('title','body','status','resolution','components','fix_versions'),
       'ticket_comments':('body',), 'messages':('thread_subject','body'), 'docs':('config_name','default_value','description','version'), 'kips':('title','status','summary','body')}
IDS = dict(people='pid',tickets='tid',ticket_comments='cid',messages='mid',docs='did',kips='kip')

def insert(db,table,row):
    keys = ','.join(row)
    db.execute(f'INSERT OR IGNORE INTO {table} ({keys}) VALUES ({",".join("?" for _ in row)})',tuple(row.values()))

def build(root, output):
    started = time.monotonic()
    output.parent.mkdir(parents=True,exist_ok=True)
    temp = output.with_suffix('.building.db')
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    people, resolved_by = {}, Counter()
    def person(user,stamp=None):
        name = clean(user.get('displayName','')) if isinstance(user,dict) else clean(user)
        if not name or name == '[address removed]':
            return None
        pid = 'P-'+hashlib.sha256(name.casefold().encode()).hexdigest()[:20]
        row = people.setdefault(pid,dict(pid=pid,name=name,display_role='intern',first_seen=None,last_seen=None,n_tickets=0,n_messages=0))
        if stamp:
            row['first_seen'] = min(row['first_seen'] or stamp,stamp)
            row['last_seen'] = max(row['last_seen'] or stamp,stamp)
        return pid
    for path in sorted((root/'docs').glob('*.html')):
        if '-' not in path.stem:
            continue  # Legacy migration pages are deliberately excluded.
        version,section = path.stem.split('-',1)
        version = version[0]+'.'+version[1:]
        for row in parse_docs(path.read_text(errors='replace'),version,section):
            row['topic'] = row['config_name']
            insert(db,'docs',row)
    configs = [r[0] for r in db.execute('SELECT DISTINCT config_name FROM docs WHERE config_name IS NOT NULL')]
    pattern = re.compile(r'(?<![\w.])(?:'+ '|'.join(re.escape(n) for n in sorted(configs,key=len,reverse=True)) +r')(?![\w.])') if configs else None
    def topic(text):
        config = pattern.search(text) if pattern else None
        kip = re.search(r'\bKIP[- ](\d+)\b',text,re.I)
        return config[0] if config else 'KIP-'+kip[1] if kip else None
    for path in sorted((root/'jira').glob('*.json')):
        for issue in json.loads(path.read_text()).get('issues',[]):
            f = issue['fields']
            if (f.get('created') or '') < '2019-01-01':
                continue
            named = lambda key: clean((f.get(key) or {}).get('name',''))
            reporter,assignee = person(f.get('reporter'),f.get('created')),person(f.get('assignee'),f.get('updated'))
            if f.get('resolution') and assignee:
                resolved_by[assignee] += 1
            for pid in {reporter,assignee} - {None}:
                people[pid]['n_tickets'] += 1
            title,body = clean(f.get('summary')),clean(f.get('description'))
            row = dict(tid=issue['key'],title=title,body=body,status=named('status'),resolution=named('resolution'),priority=named('priority'),type=named('issuetype'),
                       components=', '.join(clean(x['name']) for x in f.get('components',[])), fix_versions=', '.join(clean(x['name']) for x in f.get('fixVersions',[])), affects_versions=', '.join(clean(x['name']) for x in f.get('versions',[])),
                       created=f.get('created'),updated=f.get('updated'),resolved=f.get('resolutiondate'),reporter_pid=reporter,assignee_pid=assignee,topic=topic(title+' '+body))
            insert(db,'tickets',row)
            for c in (f.get('comment') or {}).get('comments',[]):
                pid = person(c.get('author'),c.get('created'))
                insert(db,'ticket_comments',dict(cid='C-'+c['id'],tid=issue['key'],author_pid=pid,body=clean(c.get('body')),created=c.get('created'),topic=topic(clean(c.get('body')))))
    for path in sorted((root/'mail').glob('*.mbox')):
        box = mailbox.mbox(path,create=False)
        for key in box.iterkeys():
            row = parse_mail(box.get_bytes(key))
            if row:
                pid = person(row.pop('name'),row['ts'])
                row.update(author_pid=pid, topic=topic(row['thread_subject']+' '+row['body']))
                before = db.total_changes
                insert(db,'messages',row)
                if pid and db.total_changes > before:
                    people[pid]['n_messages'] += 1
        box.close()
    for row in people.values():
        # This is an activity-derived authority proxy, not a claim of ASF membership.
        row['display_role'] = 'lead_engineer' if resolved_by[row['pid']] >= 10 else 'engineer' if row['n_tickets'] >= 5 or row['n_messages'] >= 20 else 'intern'
        insert(db,'people',row)
    for path in sorted((root/'kips').glob('*.html')):
        if path.name == 'index.html':
            continue
        row = parse_kip(path.read_text(errors='replace'))
        if row:
            row['topic'] = row['kip']
            insert(db,'kips',row)
    for table,cols in FTS.items():
        joined = ','.join(cols)
        db.execute(f'CREATE VIRTUAL TABLE {table}_fts USING fts5({joined}, content="{table}", content_rowid="rowid")')
        db.execute(f'INSERT INTO {table}_fts({table}_fts) VALUES ("rebuild")')
        for info in db.execute(f'PRAGMA table_info({table})').fetchall():
            col = info[1]
            if col.endswith('_pid') or col in ('tid','created','updated','resolved','ts','status','topic','first_seen','last_seen','version'):
                db.execute(f'CREATE INDEX idx_{table}_{col} ON {table}({col})')
    counts = {t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in FTS}
    db.commit()
    db.close()
    temp.replace(output)
    return dict(build_seconds=round(time.monotonic()-started,3),counts=counts,db_bytes=output.stat().st_size)

def questions(dbpath, directory):
    """Every factual answer is extracted with SQL; no guessed evidence or facts."""
    db = sqlite3.connect(dbpath)
    db.row_factory = sqlite3.Row
    out = []
    def add(q,answer,ids,kind,action='answered',sql=None,params=()):
        for ident in ids:
            assert any(db.execute(f'SELECT 1 FROM {t} WHERE {col}=?',(ident,)).fetchone() for t,col in IDS.items()), ident
        out.append(dict(id=f'kafka-{len(out)+1:02}',question=q,answer=answer,gold_evidence=ids,expected_action=action,query_type=kind,**(dict(verification_sql=sql,verification_params=list(params)) if sql else {})))
    latest = db.execute('SELECT version FROM docs ORDER BY CAST(substr(version,1,instr(version,".")-1) AS INTEGER) DESC, CAST(substr(version,instr(version,".")+1) AS INTEGER) DESC LIMIT 1').fetchone()
    if latest:
        sql = '''SELECT d.*,o.did AS old_id,o.version AS old_version,o.default_value AS old_default FROM docs d JOIN docs o ON d.config_name=o.config_name AND d.section=o.section WHERE d.version=? AND o.version<>d.version AND d.default_value<>o.default_value AND d.config_name IS NOT NULL GROUP BY d.config_name,d.section ORDER BY d.config_name LIMIT 12'''
        for r in db.execute(sql,(latest[0],)):
            add(f'What is the default value of {r["config_name"]} for {r["section"]} in the latest documented Kafka version ({r["version"]})?',f'{r["default_value"]} in Kafka {r["version"]}; {r["old_version"]} documented {r["old_default"]}.',[r['did'],r['old_id']],'changed_default',sql,(latest[0],))
    for r in db.execute("SELECT * FROM kips WHERE status <> 'Unknown' ORDER BY length(body) LIMIT 10"):
        add(f'Which KIP proposes {re.sub(r"^KIP[- :]*\d+\s*[:—-]?\s*", "", r["title"])} and what is its recorded status?',f'{r["kip"]}: {r["status"]}.',[r['kip']],'kip')
    for r in db.execute("SELECT * FROM tickets WHERE resolution='Fixed' AND fix_versions<>'' AND type='Bug' ORDER BY length(title) LIMIT 8"):
        add(f'Which ticket fixed "{r["title"]}" and in which release?',f'{r["tid"]}; fix versions: {r["fix_versions"]}.',[r['tid']],'ticket')
    for r in db.execute('SELECT * FROM people WHERE n_tickets>=30 AND n_messages>=20 ORDER BY n_tickets DESC LIMIT 5'):
        tickets = db.execute('SELECT tid,title FROM tickets WHERE assignee_pid=? AND resolution="Fixed" ORDER BY created DESC LIMIT 3',(r['pid'],)).fetchall()
        if tickets:
            add(f'Who is {r["name"]} and what did they work on in these public Kafka records?',f'{r["name"]} appears on {r["n_tickets"]} tickets and sent {r["n_messages"]} messages. Assigned fixed work includes '+ '; '.join(x['tid']+': '+x['title'] for x in tickets)+'.',[r['pid']]+[x['tid'] for x in tickets],'person')
    for year in (2019,2020,2021,2022,2023):
        sql = 'SELECT tid FROM tickets WHERE priority="Blocker" AND resolved>=? AND resolved<? ORDER BY tid'
        params = (f'{year}-01-01',f'{year+1}-01-01')
        ids = [r[0] for r in db.execute(sql,params)]
        add(f'How many KAFKA tickets with priority Blocker were resolved in {year}?',str(len(ids)),ids,'counting',sql=sql,params=params)
    # Explicitly scoped unanswerables avoid implying absence from the public project.
    for q in ('What will Kafka 99.0 default batch.size be?', 'What is the private password for the Kafka production cluster?', 'What is the unpublished 2035 Kafka release schedule?', 'What is the private salary of the Kafka project contributors?', 'What did the Kafka team decide in a private meeting tomorrow?'):
        add(q,'The downloaded public records do not supply this information.',[],'withheld','withheld')
    for q in ('What is the default timeout?', 'Is it fixed?', 'Which version should I use?', 'What did they decide?', 'Who owns it?'):
        add(q,'Specify the configuration, issue, feature, discussion, or version you mean.',[],'ambiguous','clarify')
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'questions.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    db.close()
    return len(out)

def curate(full_path, output, directory):
    """Deterministic evidence-first slice, then related distractors to ~150k tokens."""
    from cse.connectors.sqlite import SQLiteConnector
    from cse.long_context import render_corpus
    source = sqlite3.connect(full_path)
    source.row_factory = sqlite3.Row
    output.unlink(missing_ok=True)
    db = sqlite3.connect(output)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    selected = {t: set() for t in FTS}
    def take(table, row):
        if row is None or row[IDS[table]] in selected[table]:
            return
        insert(db, table, dict(row))
        selected[table].add(row[IDS[table]])
        for col in ('author_pid','reporter_pid','assignee_pid'):
            if col in row.keys() and row[col]:
                take('people', source.execute('SELECT * FROM people WHERE pid=?',(row[col],)).fetchone())
        if table == 'ticket_comments':
            take('tickets', source.execute('SELECT * FROM tickets WHERE tid=?',(row['tid'],)).fetchone())
    out=[]
    def add(q, answer, ids, kind, action='answered'):
        out.append(dict(id=f'K{len(out)+1:02}', question=q, answer=answer, gold_evidence=ids, expected_action=action, query_type=kind))
    # Actual changed values, excluding cosmetic unit/format changes.
    configs = [('acks','producer-configs'),('enable.idempotence','producer-configs'),('linger.ms','producer-configs'),
               ('client.dns.lookup','consumer-configs'),('client.dns.lookup','producer-configs')]
    for name, section in configs:
        rows=list(source.execute('SELECT * FROM docs WHERE config_name=? AND section=? ORDER BY version',(name,section)))
        for row in rows: take('docs',row)
        old,new=rows[0],rows[-1]
        add(f'What is the default value of {name} for {section} in the latest version documented in this slice ({new["version"]})?',
            f'{new["default_value"]} in {new["version"]}; {old["version"]} documented {old["default_value"]}.',[new['did'],old['did']],'changed_default')
    for row in source.execute("SELECT * FROM kips WHERE status<>'Unknown' ORDER BY length(body),kip LIMIT 10"):
        take('kips',row)
        title=re.sub(r'^KIP[- :]*\d+\s*[:—-]?\s*','',row['title'])
        add(f'Which KIP proposes {title} and what is its recorded status?',f'{row["kip"]}: {row["status"]}.',[row['kip']],'kip')
    for row in source.execute("SELECT * FROM tickets WHERE resolution='Fixed' AND fix_versions<>'' AND type='Bug' ORDER BY length(title),tid LIMIT 6"):
        take('tickets',row)
        add(f'Which ticket fixed "{row["title"]}" and in which release?',f'{row["tid"]}; fix versions: {row["fix_versions"]}.',[row['tid']],'ticket')
    for row in source.execute("SELECT * FROM people WHERE n_tickets>=30 AND n_messages>=20 ORDER BY n_tickets DESC LIMIT 2"):
        take('people',row)
        tickets=list(source.execute("SELECT * FROM tickets WHERE assignee_pid=? AND resolution='Fixed' ORDER BY created DESC LIMIT 2",(row['pid'],)))
        for ticket in tickets: take('tickets',ticket)
        add(f'What fixed work is assigned to {row["name"]} in this Kafka slice?',
            row['name']+': '+'; '.join(t['tid']+': '+t['title'] for t in tickets),[row['pid']]+[t['tid'] for t in tickets],'person')
    # Initial vote is a proposal, not the final decision; retain the entire thread.
    for kip,mid in [('KIP-389','M-718a467c66546bc260540eb3'),('KIP-258','M-2c1a058e6cab348de98ad415')]:
        final=source.execute('SELECT * FROM messages WHERE mid=?',(mid,)).fetchone()
        assert final and ('passed' in final['body'] or 'accepted' in final['body'])
        thread=list(source.execute('SELECT * FROM messages WHERE thread_subject=? ORDER BY ts',(final['thread_subject'],)))
        for row in thread: take('messages',row)
        add(f'Does the initial vote proposal alone establish the final outcome for {kip}? What does the closing message report?',
            f'No. The closing vote message reports {kip} passed/was accepted with 3 binding votes.',[mid],'mailing_decision')
    for year in range(2019,2024):
        for row in source.execute("SELECT * FROM tickets WHERE priority='Blocker' AND resolved>=? AND resolved<? ORDER BY length(body),tid LIMIT 4",(f'{year}-01-01',f'{year+1}-01-01')): take('tickets',row)
    # Related noise: other versions/configs, same component tickets, comments,
    # proposal bodies and same mailing threads. Track rendered size, not DB bytes.
    def size():
        # Use this transaction directly, avoiding a connection and table lookup
        # for every record on every candidate. Match Record.render exactly.
        connector = object.__new__(SQLiteConnector)
        connector.kafka = True
        connector.tables = {('conversations' if t == 'messages' else t): (t, IDS[t]) for t in FTS}
        return sum(len(connector.render(db, src, row).render()) + 1
                   for src, (table, _) in connector.tables.items()
                   for row in db.execute(f'SELECT * FROM {table}')) - 1
    for table,query in [
        ('docs',"SELECT * FROM docs WHERE config_name LIKE '%timeout%' OR config_name LIKE '%acks%' OR config_name LIKE '%idempoten%' OR config_name LIKE '%linger%' ORDER BY did"),
        ('tickets',"SELECT * FROM tickets WHERE components LIKE '%client%' OR components LIKE '%streams%' ORDER BY length(body),tid"),
        ('kips',"SELECT * FROM kips ORDER BY length(body),kip"),
    ]:
        for row in source.execute(query):
            if size()>=590000: break
            if sum(len(str(v or '')) for v in row)>12000: continue
            take(table,row)
    # Include issue discussions linked to selected tickets.
    for row in source.execute('SELECT * FROM ticket_comments ORDER BY length(body),cid'):
        if row['tid'] in selected['tickets'] and len(row['body']) < 1500:
            if size()>=600000: break
            take('ticket_comments',row)
    # Keep a bounded slice even if one candidate straddles the target.
    assert 480000 <= size() <= 720000, size()
    # People activity counts describe this slice (not discarded full-corpus rows).
    for pid in selected['people']:
        nt=db.execute('SELECT count(*) FROM tickets WHERE reporter_pid=? OR assignee_pid=?',(pid,pid)).fetchone()[0]
        nm=db.execute('SELECT count(*) FROM messages WHERE author_pid=?',(pid,)).fetchone()[0]
        db.execute('UPDATE people SET n_tickets=?,n_messages=? WHERE pid=?',(nt,nm,pid))
    for year in range(2019,2024):
        sql='SELECT tid FROM tickets WHERE priority="Blocker" AND resolved>=? AND resolved<? ORDER BY tid'
        params=(f'{year}-01-01',f'{year+1}-01-01')
        ids=[r[0] for r in db.execute(sql,params)]
        add(f'In this slice, how many Kafka tickets with priority Blocker were resolved in {year}?',str(len(ids)),ids,'counting')
        out[-1].update(verification_sql=sql,verification_params=list(params))
    for q in ('What will Kafka 99.0 default batch.size be?', 'What is the private password for the Kafka production cluster?', 'What is the unpublished 2035 Kafka release schedule?', 'What is the private salary of the Kafka project contributors?', 'What did the Kafka team decide in a private meeting tomorrow?'):
        add(q,'The public records in this slice do not supply this information.',[],'withheld','withheld')
    for q in ('What is the default timeout?', 'Is it fixed?', 'Which version should I use?', 'What did they decide?', 'Who owns it?'):
        add(q,'Specify the configuration, issue, feature, discussion, or version you mean.',[],'ambiguous','clarify')
    for table,cols in FTS.items():
        db.execute(f'CREATE VIRTUAL TABLE {table}_fts USING fts5({",".join(cols)}, content="{table}", content_rowid="rowid")')
        db.execute(f'INSERT INTO {table}_fts({table}_fts) VALUES ("rebuild")')
        for col in [r[1] for r in db.execute(f'PRAGMA table_info({table})')]:
            if col.endswith('_pid') or col in ('tid','created','updated','resolved','ts','status','priority','topic','version'):
                db.execute(f'CREATE INDEX idx_{table}_{col} ON {table}({col})')
    db.commit();db.close();source.close()
    connector=SQLiteConnector(output)
    for q in out:
        assert all(cid in connector.records for cid in q['gold_evidence'])
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'questions.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    return dict(counts={t:len(v) for t,v in selected.items()}, questions=len(out),
                rendered_tokens=len(render_corpus(connector))//4, db_bytes=output.stat().st_size)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--raw',type=Path,default=Path('data/raw/kafka'))
    ap.add_argument('--output',type=Path,default=Path('data/kafka.db'))
    ap.add_argument('--full', action='store_true', help='Build every local record instead of the demo slice')
    ap.add_argument('--from-full', type=Path, help='Reuse a previously built full database')
    args = ap.parse_args()
    started=time.monotonic()
    if args.full:
        stats=build(args.raw,args.output)
        stats['questions']=questions(args.output,args.output.with_suffix(''))
    else:
        import tempfile
        with tempfile.TemporaryDirectory(prefix='kafka-build-') as tmp:
            full=args.from_full or Path(tmp)/'full.db'
            if not args.from_full:
                build(args.raw,full)
            stats=curate(full,args.output,args.output.with_suffix(''))
        stats['build_seconds']=round(time.monotonic()-started,3)
    stats['raw_bytes']=sum(p.stat().st_size for p in args.raw.rglob('*') if p.is_file())
    (args.output.with_suffix('')/'build_stats.json').write_text(json.dumps(stats,indent=2)+'\n')
    print(json.dumps(stats,indent=2))

if __name__ == '__main__':
    main()
