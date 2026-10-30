from cse.config import Settings


def test_dataset_env_and_factory(monkeypatch):
    from cse.connectors import load_connector
    from cse.connectors.mock import MockConnector
    from cse.connectors.sqlite import SQLiteConnector
    monkeypatch.delenv('CSE_DATASET', raising=False)
    assert Settings().dataset == 'company'
    assert isinstance(load_connector(Settings()), SQLiteConnector)
    monkeypatch.setenv('CSE_DATASET', 'mock')
    assert isinstance(load_connector(Settings()), MockConnector)
    import pytest
    monkeypatch.setenv('CSE_DATASET', 'invalid')
    with pytest.raises(ValueError):
        Settings()


def test_kafka_search_puts_the_named_config_first():
    from dataclasses import replace
    from pathlib import Path
    import pytest
    from cse.config import Settings
    from cse.connectors import load_connector
    if not Path("data/kafka.db").exists():
        pytest.skip("kafka slice not built")
    c = load_connector(replace(Settings(), dataset="kafka"))
    q = "What is the default value of acks for producer-configs in the latest version documented in this slice (4.4)?"
    assert "D-4.4-producer-configs-acks" in [r.id for r in c.search("docs", q, 4)]
    q2 = "List the default value of acks in producer-configs for every documented version in this slice, oldest to newest."
    assert sum(r.id.endswith("producer-configs-acks") for r in c.search("docs", q2, 6)) >= 4
