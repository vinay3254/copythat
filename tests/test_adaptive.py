from datetime import date

from cse.adaptive import SourcePriors
from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.llm import FakeLLM
from cse.pipeline import Engine
from tests.test_pipeline import cite_all, make_jev


def test_prior_starts_neutral_with_no_weight():
    p = SourcePriors()
    assert p.mean("docs") == 0.5
    assert p.blend("docs", 0.8) == 0.8  # no observations: Jev alone


def test_updates_shift_mean_and_weight():
    p = SourcePriors(strength=10)
    for _ in range(10):
        p.update("docs", useful=False)
    assert p.mean("docs") < 0.15
    blended = p.blend("docs", 0.8)
    assert 0.4 < blended < 0.8  # pulled down, not replaced


def test_roundtrip(tmp_path):
    p = SourcePriors()
    p.update("tickets", True)
    p.save(tmp_path / "p.json")
    assert SourcePriors.load(tmp_path / "p.json").mean("tickets") == p.mean("tickets")


def test_feedback_updates_cited_and_uncited_sources():
    p = SourcePriors()
    p.feedback(searched=["tickets", "docs"], cited_sources=["tickets"], helpful=True)
    assert p.mean("tickets") > 0.5 > p.mean("docs")
    q = SourcePriors()
    q.feedback(searched=["tickets"], cited_sources=["tickets"], helpful=False)
    assert q.mean("tickets") < 0.5


def test_engine_rank_event_shows_prior_blend():
    p = SourcePriors(strength=2)
    for _ in range(20):
        p.update("docs", True)
    eng = Engine(MockConnector(), make_jev(), FakeLLM(cite_all), Combiner(), Settings(), date(2026, 10, 30), priors=p)
    _, t = eng.run("What is the current login session timeout?", budget=6)
    row = {s["source"]: s for s in t.of_type("rank")[0]["sources"]}
    assert row["docs"]["p_jev"] == 0.12
    assert row["docs"]["p_useful"] > 0.12
    assert "p_prior" in row["docs"]
