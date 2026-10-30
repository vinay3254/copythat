"""Evaluation harness: run every system under the same budget and compare (E1-E5, O1, S7).

    python -m cse.eval --system all --budget 6 [--budget-unit calls] [--data data/mock] [--fit]
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any, Callable

from cse.baseline import NaiveBaseline, make_b1
from cse.adaptive import SourcePriors
from cse.calibrate import Combiner, brier, ece, reliability_plot
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.connectors import load_connector
from cse.sql_agent import SQLAgent
from cse.long_context import LongContext
from cse.jev import Decider, default_decider, noul
from cse.pipeline import Engine
from cse.trace import Trace
from cse.types import Result

ANSWERED = ("answered", "answered_with_conflict")
ABSTAIN = ("clarify", "withheld")
SYSTEM_ORDER = ["B0", "B1", "engine-heuristic", "engine", "engine-adaptive"]
Runner = Callable[[str, int], tuple[Result, Trace]]


def evidence_pr(cited: list[str], gold: list[str]) -> tuple[float, float]:
    if not cited:
        return (1.0, 1.0) if not gold else (0.0, 0.0)
    hit = len(set(cited) & set(gold))
    return hit / len(set(cited)), (hit / len(set(gold)) if gold else 1.0)


def action_correct(result: Result, expected: str) -> bool:
    got = "answered" if result.action in ANSWERED else result.action
    return got == expected


def answer_correct(result: Result, question: dict, judge: Decider) -> bool:
    if question["expected_action"] != "answered":
        return action_correct(result, question["expected_action"])
    if result.action not in ANSWERED:
        return False
    state = f"Question: {question['question']}\nReference answer: {question['answer']}\nResponse: {result.answer}"
    q = noul(
        "True when the response states the same key facts as the reference answer. "
        "False when it states different facts, misses the key fact, or refuses.",
        meta={"query": question["answer"], "text": result.answer},
    )
    return float(judge.decide(state, {"same": q}, None, "judge")["same"]["noul"]) >= 0.5


def build_systems(
    names: list[str],
    connector,
    jev: Decider,
    heuristic: Decider,
    llm,
    settings: Settings,
    today: date | None = None,
    combiner: Combiner | None = None,
    priors=None,
) -> dict[str, Runner]:
    combiner = combiner or Combiner()
    wanted = SYSTEM_ORDER if "all" in names else names
    make: dict[str, Callable[[], Any]] = {
        "long-context": lambda: LongContext(connector, llm, settings),
        "llm-sql": lambda: SQLAgent(connector, llm, settings),
        "B0": lambda: NaiveBaseline(connector, llm, settings),
        "B1": lambda: make_b1(connector, jev, llm, combiner, settings, today),
        "engine-heuristic": lambda: Engine(connector, heuristic, llm, combiner, settings, today, name="engine-heuristic"),
        "engine": lambda: Engine(connector, jev, llm, combiner, settings, today),
        "engine-adaptive": lambda: Engine(connector, jev, llm, combiner, settings, today, name="engine-adaptive",
                                          priors=priors if priors is not None else SourcePriors()),
    }
    return {n: make[n]().run for n in wanted}


def gold_learner(priors: SourcePriors, connector) -> Callable[[dict, Result, Trace], None]:
    """Online learning from practice labels: a searched source was useful if it holds gold evidence."""
    records = getattr(connector, "records", {})

    def learn(question: dict, result: Result, trace: Trace) -> None:
        gold_sources = {(records[g].source if g in records else None) for g in question["gold_evidence"]}
        for source in dict.fromkeys(e["source"] for e in trace.of_type("retrieve")):
            priors.update(source, source in gold_sources)

    return learn


def evaluate(
    run: Runner, questions: list[dict], budget: int, judge: Decider,
    learn: Callable[[dict, Result, Trace], None] | None = None,
) -> dict:
    rows = []
    for q in questions:
        result, trace = run(q["question"], budget)
        if trace.of_type("llm_error") or any("HTTP 402" in e.get("error", "") for e in trace.of_type("fallback")):
            raise RuntimeError("Evaluation stopped: answer service unavailable or API credits exhausted; no new metrics written")
        if learn is not None:
            learn(q, result, trace)
        correct = answer_correct(result, q, judge)
        primary = getattr(judge, "primary", judge)
        if getattr(primary, "disabled", False) or getattr(primary, "last_failed", False):
            raise RuntimeError("Evaluation stopped: judge service unavailable; no new metrics written")
        rows.append({
            "question": q,
            "result": result,
            "trace": trace,
            "correct": correct,
            "action_ok": action_correct(result, q["expected_action"]),
        })
    n = len(rows) or 1
    ev = [evidence_pr(r["result"].citations, r["question"]["gold_evidence"])
          for r in rows if r["question"]["expected_action"] == "answered"]
    should = [r for r in rows if r["question"]["expected_action"] in ABSTAIN]
    did = [r for r in rows if r["result"].action in ABSTAIN]
    both = [r for r in did if r["question"]["expected_action"] in ABSTAIN]
    accuracy = sum(r["correct"] for r in rows) / n
    avg_calls = sum(r["result"].calls_used for r in rows) / n
    return {
        "rows": rows,
        "accuracy": accuracy,
        "evidence_precision": sum(p for p, _ in ev) / len(ev) if ev else 0.0,
        "evidence_recall": sum(r for _, r in ev) / len(ev) if ev else 0.0,
        "abstain_precision": len(both) / len(did) if did else 1.0,
        "abstain_recall": len(both) / len(should) if should else 1.0,
        "avg_calls": avg_calls,
        "accuracy_per_call": accuracy / avg_calls if avg_calls else 0.0,
        "avg_tokens": sum(r["result"].usage.total_tokens for r in rows) / n,
        "avg_cost": sum(r["result"].cost_usd for r in rows) / n,
        "avg_latency": sum(r["result"].latency_s for r in rows) / n,
        "fallbacks": sum(len(r["trace"].of_type("decider_switch")) for r in rows),
    }


# ---- calibration --------------------------------------------------------


def _last(trace: Trace, kind: str) -> dict | None:
    events = trace.of_type(kind)
    return events[-1] if events else None


def calibration_pairs(rows: list[dict], connector) -> dict[str, tuple[list[float], list[int]]]:
    """(probabilities, labels) for every probability the engine reports."""
    records = getattr(connector, "records", {})
    out: dict[str, tuple[list[float], list[int]]] = {
        k: ([], []) for k in ("p_useful", "p_ambiguous", "p_support", "p_sufficient", "p_underspecified")
    }

    def put(key: str, p: float, y: bool) -> None:
        out[key][0].append(float(p))
        out[key][1].append(int(y))

    for row in rows:
        q, t = row["question"], row["trace"]
        gold = set(q["gold_evidence"])
        gold_sources = {(records[g].source if g in records else None) for g in gold}
        rank = _last(t, "rank")
        if rank:
            for s in rank["sources"]:
                put("p_useful", s["p_useful"], s["source"] in gold_sources)
        amb = _last(t, "ambiguity")
        if amb:
            put("p_ambiguous", amb["p_ambiguous"], q["query_type"] == "ambiguous")
        support = _last(t, "support")
        if support:
            for rid, p in support["p_support"].items():
                put("p_support", p, rid in gold)
        rounds = [e for e in t.of_type("round") if "p_sufficient" in e]
        if rounds:
            put("p_sufficient", rounds[-1]["p_sufficient"], row["correct"] and q["expected_action"] == "answered")
            put("p_underspecified", rounds[-1]["p_underspecified"], q["query_type"] == "underspecified")
    return out


def cv_support_pairs(rows: list[dict], folds: int = 5) -> tuple[list[float], list[int], Combiner]:
    """Fit the combiner with k-fold CV over questions; return held-out p_support, labels, final model."""
    per_q = []
    for row in rows:
        support = _last(row["trace"], "support")
        if not support:
            continue
        gold = set(row["question"]["gold_evidence"])
        per_q.append([(f, int(rid in gold)) for rid, f in support["features"].items()])
    probs: list[float] = []
    labels: list[int] = []
    for k in range(folds):
        train = [x for i, q in enumerate(per_q) if i % folds != k for x in q]
        test = [x for i, q in enumerate(per_q) if i % folds == k for x in q]
        model = Combiner().fit([f for f, _ in train], [y for _, y in train])
        probs += [model.predict_features(f) for f, _ in test]
        labels += [y for _, y in test]
    every = [x for q in per_q for x in q]
    final = Combiner().fit([f for f, _ in every], [y for _, y in every])
    return probs, labels, final


def write_calibration(pairs: dict, contradiction: list[float], out_dir: Path, cv: tuple | None = None) -> Path:
    lines = ["# Calibration", "", "Every value the engine reports as a probability, against its ground-truth label.", "",
             "| Probability | n | Positives | Brier | ECE | Plot |", "|---|---|---|---|---|---|"]
    items = list(pairs.items())
    if cv:
        items.append(("p_support (5-fold CV, fitted combiner)", cv))
    for key, (p, y) in items:
        if not p:
            lines.append(f"| {key} | 0 | - | - | - | no data |")
            continue
        slug = key.split(" ")[0] + ("_cv" if "CV" in key else "")
        plot = reliability_plot(p, y, out_dir / f"reliability_{slug}.png", key)
        lines.append(f"| {key} | {len(p)} | {sum(y)} | {brier(p, y):.3f} | {ece(p, y):.3f} | {plot.name} |")
    lines += ["", "## Scores (no label)", "",
              "Contradiction strength has no ground-truth label in the data, so it is reported as a score, "
              "not a probability.", "",
              f"- contradiction_score values observed: {len(contradiction)}"
              + (f", mean {sum(contradiction) / len(contradiction):.3f}" if contradiction else "")]
    path = out_dir / "calibration.md"
    path.write_text("\n".join(lines) + "\n")
    return path


# ---- reporting ----------------------------------------------------------


def write_results(summaries: dict[str, dict], budget: int, out_dir: Path) -> Path:
    lines = [
        "# Results", "",
        f"All systems run under the same budget: {budget} retrieval calls.", "",
        "| System | Accuracy | Evidence P | Evidence R | Abstain P | Abstain R | Avg calls | Acc / call | Avg tokens / query | Avg cost $ | Avg latency s | Fallback decisions |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, m in summaries.items():
        lines.append(
            f"| {name} | {m['accuracy']:.2f} | {m['evidence_precision']:.2f} | {m['evidence_recall']:.2f} | "
            f"{m['abstain_precision']:.2f} | {m['abstain_recall']:.2f} | {m['avg_calls']:.2f} | "
            f"{m['accuracy_per_call']:.3f} | {m['avg_tokens']:.1f} | {m['avg_cost']:.6f} | {m['avg_latency']:.2f} | {m['fallbacks']} |"
        )
    if any(m["fallbacks"] for m in summaries.values()):
        lines += ["", "> **Warning:** some Jev decisions failed and were answered by the rule-based "
                  "fallback (see the last column). Those systems' numbers are not pure Jev results."]
    lines += ["", "- **engine vs B1**: effect of query-aware source prioritization (the only difference).",
              "- **B1 vs B0**: effect of evidence assessment after retrieval.",
              "- **engine vs engine-heuristic**: effect of Jev versus rule-based decisions.",
              "- **engine-adaptive**: engine plus source priors learned online from earlier questions' labels.", "",
              "## Per question", "", "| System | Q | Expected | Got | Correct | Calls | Citations |",
              "|---|---|---|---|---|---|---|"]
    for name, m in summaries.items():
        for r in m["rows"]:
            q, res = r["question"], r["result"]
            lines.append(f"| {name} | {q['id']} | {q['expected_action']} | {res.action} | "
                         f"{'yes' if r['correct'] else 'no'} | {res.calls_used} | {', '.join(res.citations)} |")
    lines += ["", "## By question type", "", "| Type | System | Correct / n | Avg tokens | Avg cost $ | Avg latency s |", "|---|---|---:|---:|---:|---:|"]
    for name, m in summaries.items():
        for kind in sorted({r['question']['query_type'] for r in m['rows']}):
            rows=[r for r in m['rows'] if r['question']['query_type']==kind]
            lines.append(f"| {kind} | {name} | {sum(r['correct'] for r in rows)}/{len(rows)} | "
                         f"{sum(r['result'].usage.total_tokens for r in rows)/len(rows):.1f} | "
                         f"{sum(r['result'].cost_usd for r in rows)/len(rows):.6f} | "
                         f"{sum(r['result'].latency_s for r in rows)/len(rows):.2f} |")
    serial = {name: {**{k:v for k,v in m.items() if k!='rows'}, 'rows': [
        {**{k:v for k,v in row.items() if k not in ('result','trace')},
         'result': row['result'].model_dump(), 'trace': row['trace'].to_dict()} for row in m['rows']]}
        for name,m in summaries.items()}
    (out_dir/'measurements.json').write_text(json.dumps(serial,indent=2,default=str)+'\n')
    path = out_dir / "results.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def run_all(
    systems: dict[str, Runner], questions: list[dict], budget: int, judge: Decider, out_dir: Path,
    connector=None, cv: tuple | None = None, learners: dict | None = None,
) -> dict[str, dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    learners = learners or {}
    summaries = {name: evaluate(run, questions, budget, judge, learners.get(name)) for name, run in systems.items()}
    write_results(summaries, budget, out_dir)
    engine_rows = summaries.get("engine", next(iter(summaries.values())))["rows"]
    contradiction = [p["contradiction_score"] for r in engine_rows for e in r["trace"].of_type("conflict")
                     for p in e["pairs"]]
    write_calibration(calibration_pairs(engine_rows, connector or MockConnector()), contradiction, out_dir, cv)
    return summaries


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Evaluate the context selection engine against baselines.")
    ap.add_argument("--system", nargs="+", default=["all"],
                    help="engine, engine-heuristic, B1, B0, or all")
    ap.add_argument("--budget", type=int, default=None)
    ap.add_argument("--budget-unit", choices=["calls", "tokens", "both"], default=None)
    ap.add_argument("--token-limit", type=int, default=None)
    ap.add_argument("--data", type=Path, default=None)
    ap.add_argument("--fit", action="store_true", help="fit the combiner with 5-fold CV first")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    from cse.heuristic import HeuristicDecider
    from cse.llm import LLMClient

    s = Settings()
    if args.budget_unit:
        s.budget_unit = args.budget_unit
    if args.token_limit:
        s.token_limit = args.token_limit
    budget = args.budget if args.budget is not None else s.budget
    out = args.out or s.report_dir
    args.data = args.data or Path("data") / s.dataset
    connector = load_connector(s, args.data)
    questions = json.loads((args.data / "questions.json").read_text())
    jev, llm = default_decider(s), LLMClient(s)
    names = ["B1" if n.lower() == "b1" else "B0" if n.lower() == "b0" else n for n in args.system]

    combiner_path = out / "combiner.json"
    combiner = Combiner.load(combiner_path) if combiner_path.exists() else Combiner()
    cv = None
    if args.fit:
        prior = build_systems(["engine"], connector, jev, HeuristicDecider(), llm, s, combiner=Combiner())
        rows = evaluate(prior["engine"], questions, budget, jev)["rows"]
        p, y, combiner = cv_support_pairs(rows)
        cv = (p, y)
        out.mkdir(parents=True, exist_ok=True)
        combiner.save(combiner_path)
        print(f"fitted combiner saved to {combiner_path}")

    priors = SourcePriors()
    systems = build_systems(names, connector, jev, HeuristicDecider(), llm, s, combiner=combiner, priors=priors)
    def checked(run):
        def invoke(question, budget):
            result, trace = run(question, budget)
            if llm.last_error:
                raise RuntimeError("Evaluation stopped: answer service failed; no new metrics written")
            return result, trace
        return invoke
    systems = {name: checked(run) for name, run in systems.items()}
    learners = {"engine-adaptive": gold_learner(priors, connector)}
    summaries = run_all(systems, questions, budget, jev, out, connector, cv, learners)
    priors.save(out / "priors_after_eval.json")
    for name, m in summaries.items():
        print(f"{name:18s} acc={m['accuracy']:.2f} evP={m['evidence_precision']:.2f} "
              f"evR={m['evidence_recall']:.2f} calls={m['avg_calls']:.2f} cost=${m['avg_cost']:.6f} "
              f"latency={m['avg_latency']:.1f}s fallbacks={m['fallbacks']}")
    print(f"wrote {out / 'results.md'} and {out / 'calibration.md'}")


if __name__ == "__main__":
    main()
