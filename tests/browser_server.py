"""Real HTTP/UI integration server with deterministic, metered model test doubles.

Only model dependencies are fake; routing, retrieval, SQL, SSE and UI are real.
Run: .venv/bin/python -m tests.browser_server
"""
import time
import re
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.sqlite import SQLiteConnector
from cse.jev import FakeJev
from cse.llm import FakeLLM
from cse.web import WebApp, make_handler


class Decisions(FakeJev):
    def __init__(self):
        super().__init__(self.rule)

    def rule(self, name, q):
        if name.startswith(('rel_', 'dir_')):
            return {'score': 3}
        if name.startswith('pair_'):
            return {'choice': 'unrelated', 'probabilities': {'contradict': 0}}
        if name == 'ambiguous':
            return {'noul': .01}
        if name == 'underspecified':
            return {'noul': .99 if q['meta']['query'] == 'Who is Priya Sharma?' else .01}
        if name.startswith('src_'):
            return {'noul': .99 if name == 'src_people' and 'Who' in q['meta']['query'] else .9 if name == 'src_tickets' else .3}
        return {'noul': .99}

    def decide(self, *args, **kwargs):
        time.sleep(.22)
        self.tokens_in += 80
        self.tokens_out += 12
        self.cost_usd += .00002
        return super().decide(*args, **kwargs)


class Answers(FakeLLM):
    def __init__(self):
        super().__init__(lambda q, ev, note: f'Uploaded document summary. [{ev[0].record.id}]' if ev and ev[0].record.source == 'uploads' else 'The current timeout is 45 seconds. [T-00001]')
        self.turn = 0

    def charge(self):
        time.sleep(.3)
        self.tokens_in += 150
        self.tokens_out += 20
        self.cost_usd += .000095
        self.estimated_calls += 1

    def answer(self, *args):
        if 'slow-engine' in args[0]: time.sleep(4)
        self.charge()
        return super().answer(*args)

    def chat(self, *args):
        messages=args[0]
        if 'Records:\n' in messages[1]['content']:
            self.charge()
            upload = re.search(r'\[(U-[A-Za-z0-9_.:-]+)\]', messages[1]['content'])
            if upload:
                return f'Uploaded document summary. [{upload[1]}]'
            return 'The current timeout is 45 seconds. [T-00001]'
        if 'slow-sql' in messages[1]['content']: time.sleep(4)
        self.charge()
        self.turn += 1
        return ('SQL: SELECT tid,body FROM tickets WHERE id=1' if self.turn == 1 else
                'ANSWER: The current timeout is 45 seconds. [T-00001]')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='cse-browser-') as directory:
        settings = Settings(dataset='company', trace_dir=Path(directory) / 'traces', report_dir=Path(directory))
        app = WebApp(settings, SQLiteConnector(), Combiner(), Decisions, Answers, date(2026, 10, 30))
        ThreadingHTTPServer(('127.0.0.1', 8613), make_handler(app, Path('web'))).serve_forever()
