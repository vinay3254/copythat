from cse.calibrate import Combiner, brier, ece, reliability_plot
from cse.types import Evidence


def _ev(records, rel, dir_, auth, fresh):
    return Evidence(record=records[0], relevance=rel, directness=dir_, authority=auth, freshness=fresh)


def test_brier_perfect_and_worst():
    assert brier([1, 0], [1, 0]) == 0
    assert brier([0, 1], [1, 0]) == 1


def test_ece_perfectly_calibrated_is_zero():
    assert ece([0.0] * 5 + [1.0] * 5, [0] * 5 + [1] * 5) == 0


def test_combiner_prefers_direct_fresh_evidence(records):
    c = Combiner()
    assert c.predict(_ev(records, 3, 3, 0.9, 0.9)) > c.predict(_ev(records, 1, 0, 0.4, 0.1))


def test_fit_changes_weights_and_roundtrips(records, tmp_path):
    X = [[1, 1, 1, 1], [0.9, 0.8, 0.9, 1], [0.1, 0, 0.3, 0.2], [0, 0.1, 0.2, 0.1]] * 3
    y = [1, 1, 0, 0] * 3
    c = Combiner().fit(X, y)
    assert c.weights != Combiner().weights
    c.save(tmp_path / "c.json")
    c2 = Combiner.load(tmp_path / "c.json")
    e = _ev(records, 2, 2, 0.5, 0.5)
    assert abs(c.predict(e) - c2.predict(e)) < 1e-12


def test_reliability_plot_writes_file(tmp_path):
    assert reliability_plot([0.1, 0.9], [0, 1], tmp_path / "r.png", "t").exists()
