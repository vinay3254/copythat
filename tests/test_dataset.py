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
