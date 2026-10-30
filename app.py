"""Demo UI: streamlit run app.py"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import altair as alt
import pandas as pd
import streamlit as st

from cse.adaptive import SourcePriors
from cse.baseline import NaiveBaseline, make_b1
from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.jev import default_decider
from cse.llm import LLMClient
from cse.pipeline import Engine
from cse.ui_data import evidence_rows, outcome_style, ranking_rows, round_rows, support_history

st.set_page_config(page_title="Context Selection Engine", page_icon="🧭", layout="wide")

EXAMPLES = {
    "Conflicting sources": "What is the API rate limit per key?",
    "Outdated doc": "What is the current login session timeout?",
    "Root cause": "What caused slow logins and has it been fixed?",
    "Vague question": "Is it fixed?",
    "Two meanings": "What is the status of Atlas?",
    "Not in the data": "What is the company's parental leave policy?",
}


@st.cache_resource
def components():
    s = Settings()
    path = s.report_dir / "combiner.json"
    combiner = Combiner.load(path) if path.exists() else Combiner()
    connector = MockConnector()
    return s, connector, default_decider(s), LLMClient(s), combiner


settings, connector, decider, llm, combiner = components()  # decider: sidebar status only
PRIORS_PATH = settings.report_dir / "priors.json"
if "priors" not in st.session_state:
    st.session_state["priors"] = SourcePriors.load(PRIORS_PATH)
priors: SourcePriors = st.session_state["priors"]


def run_system(name: str, question: str, budget: int):
    # fresh clients per system so parallel runs keep separate cost and fallback counts
    d, l = default_decider(settings), LLMClient(settings)
    if name == "Engine":
        system = Engine(connector, d, l, combiner, settings, priors=priors if adaptive else None)
    elif name == "B1 baseline (no source ranking)":
        system = make_b1(connector, d, l, combiner, settings)
    else:
        system = NaiveBaseline(connector, l, settings)
    return system.run(question, budget)


# ---- sidebar ----------------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    budget = st.slider("Retrieval budget (calls)", 0, 10, settings.budget)
    compare = st.multiselect(
        "Compare against",
        ["B1 baseline (no source ranking)", "B0 naive (search everything)"],
        default=["B1 baseline (no source ranking)"],
    )
    adaptive = st.toggle("Adaptive source priors (learn from 👍/👎)", value=False)
    if adaptive:
        with st.expander("Learned source priors", expanded=True):
            for src in sorted({s.name for s in connector.sources()}):
                n = int(priors.observations(src))
                st.write(f"**{src}**: {priors.mean(src):.2f} usefulness · {n} observations")
            if st.button("Reset priors"):
                st.session_state["priors"] = priors = SourcePriors()
                priors.save(PRIORS_PATH)
    st.divider()
    st.subheader("Try an example")
    for label, q in EXAMPLES.items():
        if st.button(label, use_container_width=True):
            st.session_state["question"] = q
    st.divider()
    jev = decider.primary
    if jev.disabled:
        st.warning("Jev unavailable: using the rule-based fallback.")
    else:
        st.caption(f"Decisions: {settings.jev_model}")
    st.caption(f"Answers: {settings.answer_model}")

# ---- main -------------------------------------------------------------------
st.title("🧭 Context Selection Engine")
st.caption("Where to look before retrieval · what to trust after retrieval · when to answer, ask, or withhold")

question = st.text_input("Ask a question about the team's docs, chats, and tickets", key="question")
go = st.button("Run", type="primary", disabled=not question)

if go and question:
    with st.spinner("Selecting sources and scoring evidence…"):
        names = ["Engine", *compare]
        with ThreadPoolExecutor(max_workers=len(names)) as pool:
            runs = dict(zip(names, pool.map(lambda n: run_system(n, question, budget), names)))
        result, trace = runs.pop("Engine")
        others = runs
    st.session_state["last"] = (question, result, trace, others)

if "last" in st.session_state:
    question, result, trace, others = st.session_state["last"]
    label, color = outcome_style(result.action)

    st.markdown(
        f"<div style='border-left:6px solid {color};padding:12px 16px;background:rgba(127,127,127,.08);"
        f"border-radius:6px'><div style='color:{color};font-weight:700;margin-bottom:6px'>{label}</div>"
        f"<div style='font-size:1.1rem'>{result.answer}</div></div>",
        unsafe_allow_html=True,
    )
    st.caption(result.explanation)

    switches = len(trace.of_type("decider_switch"))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Retrieval calls", f"{result.calls_used} / {result.budget}")
    c2.metric("Cost", f"${result.cost_usd:.5f}")
    c3.metric("Latency", f"{result.latency_s:.1f}s")
    c4.metric("Citations", len(result.citations))
    c5.metric("Fallback decisions", switches)

    searched = [e["source"] for e in trace.of_type("retrieve")]
    cited_sources = [connector.records[c].source for c in result.citations if c in connector.records]
    f1, f2, f3 = st.columns([1, 1, 6])
    if f1.button("👍 Helpful", key=f"up-{trace.id}"):
        priors.feedback(searched, cited_sources, helpful=True)
        priors.save(PRIORS_PATH)
        f3.success("Thanks: source priors updated.")
    if f2.button("👎 Not helpful", key=f"down-{trace.id}"):
        priors.feedback(searched, cited_sources, helpful=False)
        priors.save(PRIORS_PATH)
        f3.warning("Noted: the sources it relied on were down-weighted.")

    if result.citations:
        with st.expander("Cited evidence", expanded=True):
            for cid in result.citations:
                rec = connector.records.get(cid)
                if rec:
                    st.markdown(f"**[{cid}]** · {rec.source} · {rec.date} · {rec.author_role or 'unknown role'}  \n{rec.text}")

    tab1, tab2, tab3, tab4 = st.tabs(
        ["1 · Before retrieval", "2 · After retrieval", "3 · Compare systems", "4 · Full trace"]
    )

    with tab1:
        amb = trace.of_type("ambiguity")
        if amb:
            p = amb[0]["p_ambiguous"]
            st.markdown(f"**Ambiguity check:** P(too vague) = **{p:.2f}** "
                        f"(clarify before searching at ≥ {settings.ambiguity_threshold})")
            st.progress(min(max(p, 0.0), 1.0))
        rows = ranking_rows(trace, settings.source_floor)
        if rows:
            st.markdown("**Source ranking:** P(source is useful) from the question and each source's description")
            df = pd.DataFrame(rows)
            if "p_jev" in df.columns and adaptive:
                st.caption("Adaptive: bar = blend of Jev's P(useful) and the learned prior.")
            df["status"] = df.apply(lambda r: "searched" if r.searched else ("skipped" if r.skipped else "not reached"), axis=1)
            bars = alt.Chart(df).mark_bar().encode(
                x=alt.X("p_useful:Q", scale=alt.Scale(domain=[0, 1]), title="P(useful)"),
                y=alt.Y("source:N", sort="-x", title=None),
                color=alt.Color("status:N", scale=alt.Scale(
                    domain=["searched", "not reached", "skipped"], range=["#2563eb", "#93c5fd", "#cbd5e1"])),
                tooltip=["source", "p_useful", "status"],
            )
            floor = alt.Chart(pd.DataFrame({"x": [settings.source_floor]})).mark_rule(
                color="#dc2626", strokeDash=[4, 4]).encode(x="x:Q")
            st.altair_chart(bars + floor, use_container_width=True)
            st.caption(f"Red line: sources below {settings.source_floor} are skipped.")
        elif not amb or result.action == "clarify":
            st.info("Stopped before ranking: the question was too vague to search.")

    with tab2:
        rr = round_rows(trace)
        if rr:
            st.markdown("**Retrieval rounds** (best source first, stop when sufficient)")
            st.dataframe(pd.DataFrame(rr), hide_index=True, use_container_width=True)
        ev = evidence_rows(trace, connector.records, result.citations)
        if ev:
            st.markdown("**Evidence scores**: relevance and directness from Jev (0–3); "
                        "credibility = authority × freshness settles conflicts")
            st.dataframe(
                pd.DataFrame(ev),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "p_support": st.column_config.ProgressColumn("P(supports)", min_value=0, max_value=1, format="%.2f"),
                    "credibility": st.column_config.ProgressColumn("credibility", min_value=0, max_value=1, format="%.2f"),
                    "text": st.column_config.TextColumn("text", width="large"),
                },
            )
        hist = support_history(trace)
        if len({h["step"] for h in hist}) > 1:
            st.markdown("**How evidence weights changed** as each round added and re-scored evidence")
            chart = alt.Chart(pd.DataFrame(hist)).mark_line(point=True).encode(
                x=alt.X("step:O", title="scoring step"),
                y=alt.Y("p_support:Q", scale=alt.Scale(domain=[0, 1]), title="P(supports)"),
                color=alt.Color("id:N", title="record"),
                tooltip=["id", "step", "p_support"],
            )
            st.altair_chart(chart, use_container_width=True)
        conflicts = [p for e in trace.of_type("conflict") for p in e["pairs"]]
        if conflicts:
            st.markdown("**Contradictions found:** " + ", ".join(f"{p['a']} vs {p['b']}" for p in conflicts))
        if not rr and not ev:
            st.info("No retrieval happened for this question.")

    with tab3:
        if not others:
            st.info("Pick a baseline in the sidebar to compare.")
        else:
            table = [{"system": "Engine", "outcome": outcome_style(result.action)[0], "calls": result.calls_used,
                      "latency s": result.latency_s, "citations": ", ".join(result.citations), "answer": result.answer}]
            for name, (res, _) in others.items():
                table.append({"system": name, "outcome": outcome_style(res.action)[0], "calls": res.calls_used,
                              "latency s": res.latency_s, "citations": ", ".join(res.citations), "answer": res.answer})
            st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True,
                         column_config={"answer": st.column_config.TextColumn("answer", width="large")})
            st.caption("Same question, same budget. B1 is the engine with only query-aware source ranking removed.")

    with tab4:
        st.caption(f"Trace {trace.id}: every decision is an event with id, parent, and timestamp.")
        for e in trace.events:
            indent = "　　" if e.get("parent") else ""
            body = {k: v for k, v in e.items() if k not in ("seq", "ts", "id", "parent", "type")}
            with st.expander(f"{indent}{e['id']} · {e['type']}" + (f" (in {e['parent']})" if e.get("parent") else "")):
                st.code(json.dumps(body, indent=2, default=str), language="json")
else:
    st.info("Type a question or pick an example in the sidebar, then press Run.")
    st.image("docs/workflow.png", use_container_width=True)
