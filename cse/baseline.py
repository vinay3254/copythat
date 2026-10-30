"""Baseline ladder (R7).

B0 naive: round-robin over sources, no checks, every chunk to the LLM.
B1 required baseline: the engine with query-aware source ranking removed and
everything else identical, so engine vs B1 isolates source prioritization.
"""

from __future__ import annotations

import time
from datetime import date

from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.base import Connector
from cse.connectors.budget import BudgetedConnector, BudgetExceeded
from cse.pipeline import Engine
from cse.trace import Trace
from cse.progress import observe_client, observe_run, latency_breakdown, emit
from cse.usage import snapshot, usage_delta
from cse.types import Evidence, Result


def make_b1(connector: Connector, jev, llm, combiner: Combiner, settings: Settings, today: date | None = None) -> Engine:
    return Engine(connector, jev, llm, combiner, settings, today, rank=False, name="B1")


class NaiveBaseline:
    def __init__(self, connector: Connector, llm, settings: Settings) -> None:
        self.connector = connector
        self.llm = observe_client(llm, "answer")
        self.settings = settings

    @observe_run
    def run(self, question: str, budget: int | None = None) -> tuple[Result, Trace]:
        s = self.settings
        budget = s.budget if budget is None else budget
        trace = Trace(question, "B0")
        conn = BudgetedConnector(observe_client(self.connector, "retrieval"), budget, s.budget_unit, s.token_limit, trace)
        usage0 = (snapshot(None), snapshot(self.llm))
        t0 = time.perf_counter()
        order = sorted(conn.sources(), key=lambda src: src.name)
        seen: dict[str, Evidence] = {}
        pass_n = 0
        try:
            while order and not conn.exhausted:
                pass_n += 1
                for src in order:
                    for r in conn.search(src.name, question, s.top_k * pass_n):
                        seen.setdefault(r.id, Evidence(record=r))
        except BudgetExceeded:
            pass
        evidence = list(seen.values())
        if evidence:
            text, cites = self.llm.answer(question, evidence)
            action = "answered" if cites else "withheld"
        else:
            text, cites, action = "No evidence found.", [], "withheld"
        trace.add("answer", action=action, text=text, citations=cites)
        usage = usage_delta(usage0, None, self.llm)
        result = Result(
            question=question,
            action=action,
            answer=text,
            citations=cites,
            explanation="Searched every source in fixed order with an even budget split.",
            calls_used=conn.calls,
            budget=budget,
            usage=usage, cost_usd=usage.total_cost_usd,
            latency_breakdown=latency_breakdown(),
                latency_s=round(time.perf_counter() - t0, 3),
            trace_id=trace.id,
        )
        trace.add("result", **result.model_dump(exclude={"question"}))
        trace.save(s.trace_dir)
        return result, trace
