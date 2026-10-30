"""Request-local progress and timings; no counters or callbacks on shared clients."""
from contextvars import ContextVar
from functools import wraps
import time

from cse.types import Usage
from cse.usage import snapshot

_current = ContextVar('cse_progress', default=None)
STAGES = {'routing': 'Ranking sources', 'ambiguity': 'Checking the question',
          'rank_sources': 'Ranking sources', 'score_evidence': 'Scoring evidence',
          'conflicts': 'Checking evidence', 'assessment': 'Checking evidence',
          'sufficiency': 'Checking evidence', 'answer': 'Writing the answer',
          'clarify': 'Clarifying the question', 'chat': 'Writing SQL'}


class Progress:
    def __init__(self, callback):
        self.callback = callback
        self.usage = Usage()
        self.latency = dict(decisions=0.0, retrieval=0.0, answer=0.0)
        self.deltas = 0

    def emit(self, event, payload):
        if self.callback:
            self.callback(event, payload)


def emit(event, **payload):
    progress = _current.get()
    if progress:
        if event == 'answer_delta':
            progress.deltas += 1
        progress.emit(event, payload)


def latency_breakdown():
    progress = _current.get()
    return {k: round(v, 6) for k, v in progress.latency.items()} if progress else {}


def add_latency(stage, seconds):
    progress = _current.get()
    if progress:
        progress.latency[stage] += seconds


def observe_run(fn):
    @wraps(fn)
    def run(*args, progress=None, **kwargs):
        token = _current.set(Progress(progress))
        try:
            emit('stage', name='Checking the question')
            return fn(*args, **kwargs)
        finally:
            _current.reset(token)
    return run


class Observed:
    def __init__(self, client, kind):
        self.client = client
        self.kind = kind

    def __getattr__(self, name):
        value = getattr(self.client, name)
        if name not in ('decide', 'answer', 'clarify', 'chat', 'search') or not callable(value):
            return value

        @wraps(value)
        def call(*args, **kwargs):
            progress = _current.get()
            if progress is None:
                return value(*args, **kwargs)
            purpose = (kwargs.get('purpose') or (args[3] if len(args) > 3 else name)) if name == 'decide' else name
            emit('stage', name='Searching sources' if name == 'search' else STAGES.get(purpose, 'Scoring evidence'))
            before = snapshot(self.client)
            delta_count = progress.deltas
            start = time.perf_counter()
            try:
                output = value(*args, **kwargs)
            finally:
                key = {'decision': 'decisions', 'answer': 'answer', 'retrieval': 'retrieval'}[self.kind]
                progress.latency[key] += time.perf_counter() - start
                if self.kind != 'retrieval':
                    after = snapshot(self.client)
                    part = getattr(progress.usage, self.kind)
                    part.tokens_in += after[0] - before[0]
                    part.tokens_out += after[1] - before[1]
                    part.cost_usd = round(part.cost_usd + after[2] - before[2], 12)
                    part.estimated = part.estimated or after[3] > before[3]
                    u = progress.usage
                    u.total_tokens = u.decision.tokens_in + u.decision.tokens_out + u.answer.tokens_in + u.answer.tokens_out
                    u.total_cost_usd = round(u.decision.cost_usd + u.answer.cost_usd, 12)
                    emit('usage', **u.model_dump())
            if name == 'answer' and progress.deltas == delta_count and output[0]:
                emit('answer_delta', text=output[0])
            return output
        return call


def observe_client(client, kind):
    return Observed(client, kind)
