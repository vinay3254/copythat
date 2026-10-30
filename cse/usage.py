"""Per-query deltas over cumulative client meters, including estimated calls."""
from cse.types import AnswerUsage, TokenUsage, Usage


def snapshot(client) -> tuple[int, int, float, int]:
    # Heuristic deciders and third-party test doubles may have no token meter.
    return (getattr(client, 'tokens_in', 0), getattr(client, 'tokens_out', 0),
            getattr(client, 'cost_usd', 0.0), getattr(client, 'estimated_calls', 0))


def usage_delta(before, decision, answer) -> Usage:
    parts = []
    for start, client in zip(before, (decision, answer)):
        parts.append(tuple(end - old for old, end in zip(start, snapshot(client))))
    d, a = parts
    decision_usage = TokenUsage(tokens_in=d[0], tokens_out=d[1], cost_usd=round(d[2], 12), estimated=d[3] > 0)
    answer_usage = AnswerUsage(tokens_in=a[0], tokens_out=a[1], cost_usd=round(a[2], 12), estimated=a[3] > 0)
    return Usage(decision=decision_usage, answer=answer_usage,
                 total_tokens=sum(d[:2]) + sum(a[:2]),
                 total_cost_usd=round(decision_usage.cost_usd + answer_usage.cost_usd, 12))
