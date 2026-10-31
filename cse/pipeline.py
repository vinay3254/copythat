"""The engine: rank sources, retrieve under budget, assess evidence, then answer,
clarify, or withhold (R1-R6). See README sections 3 and 5.
"""

from __future__ import annotations

import time
import re
from datetime import date, datetime

from cse.clarification import clarifying_question, readable_text
from cse.calibrate import Combiner
from cse.config import Settings
from cse.conflicts import drop_settled, Conflict, find_conflicts, resolve
from cse.connectors.base import Connector
from cse.connectors.budget import BudgetedConnector, BudgetExceeded
from cse.jev import Decider, noul
from cse.ranking import check_ambiguity, rank_sources, route_sources
from cse.scoring import mark_superseded, score_evidence
from cse.trace import Trace
from cse.progress import observe_client, observe_run, latency_breakdown, emit
from cse.usage import snapshot, usage_delta
from cse.types import Evidence, Result, Source
from cse.memory import capture_text

SUFFICIENT = (
    "True when the accepted evidence fully and consistently answers the query. "
    "For yes/no questions about whether some source, message or claim establishes or is correct about a fact, "
    "it is also True when the evidence shows the authoritative value of that fact, because the answer can then be given "
    "(for example: chat messages do not establish it; the ticket does). "
    "False when key facts are missing, only loosely related, or contradictory."
    " For a briefing, overview or summary of an uploaded document, True when the evidence contains "
    "the document content needed to summarize it; the evidence does not need to contain a pre-written summary."
)
UNDERSPECIFIED = (
    "True when the evidence shows the query could refer to clearly different things "
    "(for example two different systems or products sharing a name), so the user must say which. "
    "False when the evidence is about one thing."
    " A request to summarize a whole uploaded document is not underspecified merely because that document covers multiple topics."
)


def claim_fact_query(question):
    """Focus retrieval on the fact being challenged, not the noisy source label."""
    patterns = [
        r'^(?:do|does|can|did)\b.+?\b(?:establish|establishes|confirm|confirms|prove|proves|determine|determines)\s+(.+?)[?]?$',
        r'^is\b.+?\b(?:guess|claim|statement|assertion)\s+(?:of|that|about)\s+(.+?)\s+(?:correct|true|accurate)[?]?$',
    ]
    for pattern in patterns:
        match = re.search(pattern, question.strip(), re.I)
        if match:
            return match[1].rstrip('?').strip()
    return question


def _said(evidence, record_id, limit=200):
    e = evidence.get(record_id)
    text = " ".join(e.record.text.split()) if e else ""
    return text[:limit].replace('"', "'")


def is_refusal(text: str) -> bool:
    """The answer writer refused (it was told to reply exactly "insufficient evidence").
    An answer that merely mentions the phrase, e.g. quoting a requirement, is not a refusal."""
    return text.strip().lower().startswith("insufficient evidence")


class Engine:
    def __init__(
        self,
        connector: Connector,
        jev: Decider,
        llm,
        combiner: Combiner,
        settings: Settings,
        today: date | None = None,
        rank: bool = True,
        name: str = "engine",
        priors=None,
    ) -> None:
        self.connector = connector
        self.jev = observe_client(jev, "decision")
        self.llm = observe_client(llm, "answer")
        self.combiner = combiner
        self.settings = settings
        self.today = today or date.today()
        self.rank = rank
        self.name = name
        self.priors = priors  # optional SourcePriors (adaptive source selection)

    # ---- stages -------------------------------------------------------

    def _order(self, query: str, sources: list[Source], trace: Trace, routing=None) -> tuple[list[Source], dict[str, float]]:
        if not self.rank:
            order = sorted(sources, key=lambda s: s.name)
            trace.add("order", mode="fixed_round_robin", sources=[s.name for s in order])
            return order, {}
        ranked = rank_sources(self.jev, query, sources, trace, answers=routing)
        if self.priors is not None:
            rank_event = trace.of_type("rank")[-1]
            rows = []
            for src, p_jev in ranked:
                rows.append({"source": src.name, "p_jev": p_jev, "p_prior": round(self.priors.mean(src.name), 4),
                             "n_obs": self.priors.observations(src.name),
                             "p_useful": self.priors.blend(src.name, p_jev)})
            rows.sort(key=lambda r: r["p_useful"], reverse=True)
            rank_event["sources"] = rows
            by_name = {s.name: s for s in sources}
            ranked = [(by_name[r["source"]], r["p_useful"]) for r in rows]
        probs = {s.name: p for s, p in ranked}
        order = [s for s, p in ranked if p >= self.settings.source_floor] or [ranked[0][0]]
        return order, probs

    def _check(
        self, query: str, usable: list[Evidence], unresolved: list[Conflict], trace: Trace, outdated: list[tuple[Evidence, str]] = ()
    ) -> tuple[float, float]:
        if not usable:
            return 0.0, 0.0
        lines = [f"Today: {self.today.isoformat()}", f"Query: {query}", "Accepted evidence:"]
        lines += [e.record.render() for e in usable]
        if outdated:
            # Questions about what changed need the older values; they are context, not the current answer.
            lines.append("Outdated records, contradicted by the accepted evidence named after each:")
            lines += [f"{e.record.render()} (outdated; contradicted by {winner})" for e, winner in outdated]
        if unresolved:
            lines.append("Unresolved contradictions: " + "; ".join(f"{a} vs {b}" for a, b, _ in unresolved))
        texts = " ".join(e.record.text for e in usable)
        answers = self.jev.decide(
            "\n".join(lines),
            {
                "sufficient": noul(SUFFICIENT, meta={"query": query, "text": texts}),
                "underspecified": noul(UNDERSPECIFIED, meta={"query": query, "text": texts}),
            },
            trace,
            "sufficiency",
        )
        return float(answers["sufficient"]["noul"]), float(answers["underspecified"]["noul"])

    def _direct_stop(self, usable, src, order, probs, searched, p_suf, unresolved):
        """Skip confirmation only for a direct, recent authoritative record when
        every other source was ranked unlikely. Older docs still need checking.
        The fixed-order ablation has no ranking signal and keeps confirmation.
        """
        if not self.rank or unresolved or p_suf < .9 or not usable:
            return False
        if src.name == 'docs' or probs.get(src.name, 0) < .7:
            return False
        if any(probs.get(other.name, 1) > .35 for other in order if other.name not in searched):
            return False
        return any(e.record.source == src.name and e.directness >= 2.8
                   and e.authority >= .75 and e.freshness >= .5
                   and e.p_support >= .7 and not e.superseded_by for e in usable)

    # ---- main loop ----------------------------------------------------

    @observe_run
    def run(self, question: str, budget: int | None = None) -> tuple[Result, Trace]:
        original_question = question
        memory = getattr(self.connector, "memory_store", None)
        memory_context = []
        checked = None
        captured = False
        answer_snapshot = None
        s = self.settings
        budget = s.budget if budget is None else budget
        trace = Trace(question, self.name)
        conn = BudgetedConnector(observe_client(self.connector, "retrieval"), budget, s.budget_unit, s.token_limit, trace)
        usage0 = (snapshot(self.jev), snapshot(self.llm))
        t0 = time.perf_counter()
        sources = conn.sources()
        by_name = {src.name: src for src in sources}

        def finish(action: str, answer: str, citations: list[str] | None = None, explanation: str = ""):
            if action == "clarify":
                answer = readable_text(answer, getattr(self.connector, "records", {}))
            if action in ("clarify", "withheld"):
                emit("answer_delta", text=answer)
            trace.add("answer", action=action, text=answer, citations=citations or [])
            usage = usage_delta(usage0, self.jev, self.llm)
            result = Result(
                question=original_question,
                action=action,
                answer=answer,
                citations=citations or [],
                explanation=explanation,
                calls_used=conn.calls,
                budget=budget,
                usage=usage,
                cost_usd=usage.total_cost_usd,
                latency_breakdown=latency_breakdown(),
                latency_s=round(time.perf_counter() - t0, 3),
                trace_id=trace.id,
                memory_checked=checked,
                remembered=captured,
            )
            if memory and not captured and not checked:
                memory.save_answer(result, s.dataset + ':' + self.name, self.connector, baseline=answer_snapshot)
            trace.add("latency_breakdown", **result.latency_breakdown)
            trace.add("result", **result.model_dump(exclude={"question"}))
            trace.save(s.trace_dir)
            return result, trace

        if memory:
            fact = capture_text(question)
            if fact:
                if not memory.settings()['enabled']:
                    return finish('answered', 'Memory is disabled. Enable it in the Memory panel to save facts.')
                item = memory.add(fact)
                captured = True
                emit('remembered', id=item['id'])
                emit('answer_delta', text='Remembered.')
                return finish('answered', f"Remembered [{item['id']}].", [item['id']])
            hit, reason = memory.reuse(question, s.dataset + ':' + self.name, self.connector)
            trace.add('memory_hit' if hit else 'memory_miss', reason=reason)
            if hit:
                checked = datetime.now().astimezone().isoformat(timespec='seconds')
                emit('answer_delta', text=hit['answer'])
                return finish('answered', hit['answer'], hit['citations'], 'From memory · checked ' + checked)
            if memory.settings()['enabled']:
                candidates = memory.search(question, 8)
                if candidates:
                    state = f"Query: {question}\nUser-requested memories:\n" + '\n'.join(r.render() for r in candidates)
                    decision = self.jev.decide(state, {'memory_disambiguates': noul(
                        'True only when these memories clearly and uniquely resolve the identity or meaning '
                        'of an ambiguous name or reference in the query. False for a mere keyword match, '
                        'conflicting identities, or an unrelated preference.',
                        meta={'query': question, 'text': ' '.join(r.text for r in candidates)})}, trace, 'memory_context')
                    if float(decision['memory_disambiguates']['noul']) >= .95:
                        memory_context = candidates
                        question += "\nIdentity context explicitly remembered by the user: " + ' '.join(r.render() for r in candidates)
                        trace.add('memory_context', ids=[r.id for r in candidates])

        retrieval_query = claim_fact_query(question)
        if retrieval_query != question:
            trace.add('claim_query', original=question, fact_query=retrieval_query)

        # 1. ambiguity, before spending budget
        routing = None
        if self.rank:
            p_amb, routing = route_sources(self.jev, retrieval_query, sources, trace)
        else:
            p_amb = check_ambiguity(self.jev, question, trace)
        if p_amb >= s.ambiguity_threshold:
            return finish("clarify", self.llm.clarify(question, []))

        # 2. source selection before retrieval
        order, probs = self._order(retrieval_query, sources, trace, routing)

        # 3. budgeted retrieval loop; each pass searches deeper
        evidence: dict[str, Evidence] = {}
        required_records = getattr(self.connector, 'required_record_ids', frozenset())
        usable: list[Evidence] = []
        losers: dict[str, str] = {}
        unresolved: list[Conflict] = []
        p_suf = 0.0
        confirming = False  # sufficient already; waiting for the confirmation source
        done = False
        pass_n = 0
        predicted_features = {}
        while not done and not conn.exhausted:
            pass_n += 1
            found_new = False
            for src in order:
                if conn.exhausted:
                    break
                rnd = trace.begin("round", source=src.name, pass_n=pass_n)
                try:
                    records = conn.search(src.name, retrieval_query, s.top_k * pass_n)
                except BudgetExceeded:
                    trace.end()
                    break
                new = [r for r in records if r.id not in evidence]
                rnd["new_ids"] = [r.id for r in new]
                if not new:
                    searched_n = len({e["source"] for e in trace.of_type("retrieve")})
                    if confirming and searched_n >= min(s.min_sources_before_stop, len(order)):
                        rnd["decision"] = "stop: sufficient, confirmation found nothing newer"
                        trace.end()
                        done = True
                        break
                    rnd["decision"] = "no new evidence"
                    trace.end()
                    continue
                found_new = True
                for e in score_evidence(self.jev, question, new, by_name, s, self.today, trace,
                                            image_for=getattr(self.connector, "image_for", None)):
                    evidence[e.record.id] = e
                everything = list(evidence.values())
                mark_superseded(everything, s.supersede_penalty)
                for e in everything:
                    features = tuple(e.features())
                    if predicted_features.get(e.record.id) != features:
                        e.p_support = self.combiner.predict(e)
                        predicted_features[e.record.id] = features
                accepted = [e for e in everything if e.p_support >= s.accept_threshold]
                trace.add(
                    "support",
                    p_support={e.record.id: round(e.p_support, 4) for e in everything},
                    superseded={e.record.id: e.superseded_by for e in everything if e.superseded_by},
                    features={e.record.id: [round(v, 4) for v in e.features()] for e in everything},
                )

                losers, unresolved = {}, []
                assessment = {}
                texts = " ".join(e.record.text for e in accepted)
                checks = {
                    "sufficient": noul(SUFFICIENT, meta={"query": question, "text": texts}),
                    "underspecified": noul(UNDERSPECIFIED, meta={"query": question, "text": texts}),
                } if accepted else None
                check_state = f"\nToday: {self.today.isoformat()}"
                conflicts = find_conflicts(self.jev, question, accepted, s.conflict_top_n, trace,
                                          checks, check_state, assessment)
                for c in conflicts:
                    winner = resolve(c, evidence, s.conflict_margin)
                    if winner is None:
                        unresolved.append(c)
                    else:
                        loser = c[1] if winner == c[0] else c[0]
                        losers[loser] = winner
                unresolved = drop_settled(unresolved, losers)
                usable = sorted(
                    (e for e in accepted if e.record.id not in losers),
                    key=lambda e: e.p_support,
                    reverse=True,
                )

                if conflicts:
                    # Resolution may remove evidence, or leave contradictions. Never
                    # reuse a sufficiency judgment made on a different evidence set.
                    p_suf, p_under = self._check(question, usable, unresolved, trace,
                                                 [(evidence[l], w) for l, w in losers.items() if l in evidence])
                elif assessment:
                    p_suf = float(assessment["sufficient"]["noul"])
                    p_under = float(assessment["underspecified"]["noul"])
                else:
                    p_suf, p_under = 0.0, 0.0
                rnd.update(
                    p_sufficient=p_suf,
                    p_underspecified=p_under,
                    losers=dict(losers),
                    unresolved=[[a, b] for a, b, _ in unresolved],
                )
                if p_under >= s.underspecified_threshold:
                    rnd["decision"] = "clarify: query underspecified"
                    trace.end()
                    return finish("clarify", clarifying_question([e.record for e in usable], question), [e.record.id for e in usable])
                if required_records.difference(evidence):
                    rnd['decision'] = 'continue: reading remaining document parts before summarizing'
                    trace.add('document_coverage', read=len(required_records.intersection(evidence)), total=len(required_records))
                    trace.end()
                    continue
                searched_n = len({e["source"] for e in trace.of_type("retrieve")})
                searched_sources = {e['source'] for e in trace.of_type('retrieve')}
                fast_stop = self._direct_stop(usable, src, order, probs, searched_sources, p_suf, unresolved)
                need = 1 if fast_stop else min(s.min_sources_before_stop, len(order))
                if fast_stop:
                    trace.add('direct_stop', source=src.name, reason='direct recent authoritative evidence; other sources unlikely')
                if p_suf >= s.sufficiency_threshold and not unresolved and searched_n >= need:
                    rnd["decision"] = "stop: sufficient"
                    trace.end()
                    done = True
                    break
                confirming = p_suf >= s.sufficiency_threshold and not unresolved
                if confirming:
                    rnd["decision"] = "continue: sufficient, confirming with next source for newer evidence"
                    trace.end()
                    continue
                rnd["decision"] = "continue: " + ("unresolved conflict" if unresolved else "insufficient")
                trace.end()
            if not found_new:
                break

        # 4. outcome
        searched = [e["source"] for e in trace.of_type("retrieve")]
        if required_records.difference(evidence):
            read = len(required_records.intersection(evidence))
            return finish('withheld', f'Read {read} of {len(required_records)} document parts before the retrieval budget ran out. '
                          'Increase effort or ask about a specific section to continue.', explanation=self._explain(probs, searched, []))
        if not usable:
            where = ", ".join(dict.fromkeys(searched)) or "no source (budget 0)"
            return finish("withheld", f"No supporting evidence found. Searched: {where}.",
                          explanation=self._explain(probs, searched, []))
        sufficient = p_suf >= s.sufficiency_threshold
        if unresolved:
            action = "answered_with_conflict"
            note = "These records contradict each other and neither clearly wins: " + "; ".join(
                f"{a} vs {b}" for a, b, _ in unresolved
            ) + ". Present both sides and say the answer is uncertain."
        elif sufficient:
            action = "answered"
            note = ""
        else:
            found = ", ".join(e.record.id for e in usable)
            return finish(
                "withheld",
                f"Not enough evidence to answer reliably. Partial evidence: {found}. "
                "Missing: a record that directly answers the question.",
                [],
                self._explain(probs, searched, []),
            )
        stale = {e.record.id: e.superseded_by for e in usable if e.superseded_by}
        # Quote what each outdated record says, so the answer can explain it without citing it as support.
        notes = [f"{l} is contradicted by {w} (fresher or more authoritative); it said: \"{_said(evidence, l)}\""
                 for l, w in losers.items()]
        notes += [f"{old} is outdated, superseded by {new}" for old, new in stale.items()]
        note = " ".join([note] + notes).strip()
        if memory_context:
            # Preserve the identity evidence in the answer even when another source supplies the fact.
            present = {e.record.id for e in usable}
            usable += [Evidence(record=r, authority=.95, p_support=1) for r in memory_context if r.id not in present]
            note += " Cite the remembered identity context used to resolve the question."
        if memory:
            answer_snapshot = memory.prepare_answer(original_question, self.connector, {e.record.id: e.record for e in usable})
        text, cites = self.llm.answer(question, usable, note)
        if not text:
            error = getattr(self.llm, "last_error", "") or "empty response"
            trace.add("llm_error", error=error)
            return finish("withheld", f"Answer generation failed ({error[:80]}); evidence was found: "
                          + ", ".join(e.record.id for e in usable) + ".",
                          explanation=self._explain(probs, searched, []))
        if not cites or is_refusal(text):
            return finish("withheld", "The available evidence does not support an answer.",
                          explanation=self._explain(probs, searched, []))
        if memory_context:
            for record in memory_context:
                if record.id not in cites:
                    cites.append(record.id)
                    text += f" [{record.id}]"
        return finish(action, text, cites, self._explain(probs, searched, cites))

    def _explain(self, probs: dict[str, float], searched: list[str], cites: list[str]) -> str:
        searched_u = list(dict.fromkeys(searched))
        if probs:
            used = ", ".join(f"{n} (P={probs[n]:.2f})" for n in searched_u) or "nothing"
            skipped = [n for n in probs if n not in searched_u]
            parts = [f"Searched {used}"]
            if skipped:
                parts.append("skipped " + ", ".join(f"{n} (P={probs[n]:.2f})" for n in skipped))
            text = "; ".join(parts) + "."
        else:
            text = f"Searched sources in fixed order: {', '.join(searched_u) or 'none'}."
        if cites:
            text += f" Answer based on {', '.join(cites)}."
        return text
