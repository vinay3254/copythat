"""Dataset selection shared by command-line, web, MCP, and evaluation."""
from pathlib import Path


def load_connector(settings, data_dir: Path | None = None):
    from cse.connectors.mock import MockConnector
    from cse.connectors.sqlite import SQLiteConnector
    if data_dir is not None:
        data_dir = Path(data_dir)
        db = data_dir.with_suffix('.db')
        return SQLiteConnector(db) if db.exists() else MockConnector(data_dir)
    return SQLiteConnector(Path('data') / (settings.dataset + '.db')) if settings.dataset != 'mock' else MockConnector()
