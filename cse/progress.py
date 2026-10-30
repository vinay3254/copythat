"""Request-local progress and timings; no counters or callbacks on shared clients."""
from contextvars import ContextVar
from contextlib import contextmanager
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
        self.step_count = 0

    def emit(self, event, payload):
        if self.callback:
            self.callback(event, payload)


def emit(event, **payload):
    progress = _current.get()
    if progress:
        if event == 'answer_delta':
            progress.deltas += 1
        progress.emit(event, payload)


@contextmanager
def activity(name, detail=''):
    """Publish observable operations, with no model prompts or reasoning."""
    progress = _current.get()
    step = dict(name=name, detail=detail)
    if progress is None:
        yield step
        return
    progress.step_count += 1
    step.update(id=f's{progress.step_count}', status='running', started_at=time.time())
    started = time.perf_counter()
    emit('stage', name=name)
    emit('activity', step=dict(step))
    try:
        yield step
    except Exception:
        step.update(status='error', detail='Operation could not finish.')
        raise
    else:
        if step['status'] == 'running':
            step['status'] = 'done'
    finally:
        step['duration_s'] = round(time.perf_counter() - started, 3)
        emit('activity', step=dict(step))


def operation_summary(name, purpose, output):
    if name == 'search':
        return f'{len(output)} records returned.'
    if name == 'decide' and isinstance(output, dict):
        if purpose in ('routing', 'rank_sources'):
            sources = [(key[4:], value.get('noul')) for key, value in output.items() if key.startswith('src_')]
            ranked = sorted(((source, p) for source, p in sources if isinstance(p, (int, float))), key=lambda item: item[1], reverse=True)
            return 'Source usefulness: ' + ', '.join(f'{source} {p:.0%}' for source, p in ranked) + '.'
        if 'sufficient' in output:
            return f"Evidence sufficiency: {output['sufficient'].get('noul', 0):.0%}."
        if 'ambiguous' in output:
            return f"Question ambiguity: {output['ambiguous'].get('noul', 0):.0%}."
        return f'{len(output)} checks completed.'
    if name == 'answer':
        return f'Answer drafted with {len(output[1])} citations.' if isinstance(output, tuple) and len(output) > 1 else 'Answer draft received.'
    if name == 'clarify':
        return 'Clarifying question prepared.'
    return 'Model response received.'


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
            label = f'Searching {args[0] if args else kwargs.get("source", "sources")}' if name == 'search' else STAGES.get(purpose, 'Scoring evidence')
            if name == 'chat':
                label = 'Reading supplied context' if self.kind == 'answer' and purpose == 'chat' and len(args) > 0 and 'Records:\n' in str(args[0][-1].get('content', '')) else 'Planning database query or answer'
            before = snapshot(self.client)
            delta_count = progress.deltas
            start = time.perf_counter()
            try:
                with activity(label, 'Read-only source search.' if name == 'search' else '') as step:
                    output = value(*args, **kwargs)
                    step['detail'] = operation_summary(name, purpose, output)
                    if (name == 'answer' and not output[0]) or (name in ('chat', 'clarify') and not output):
                        step.update(status='error', detail='Answer service returned no response. Check its connection and retry.')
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
