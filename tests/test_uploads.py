import io
import zipfile

from cse.connectors.mock import MockConnector
from cse.uploads import UploadStore, UploadsConnector, parse_document


def _docx(paragraphs):
    xml = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="w"><w:body>{xml}</w:body></w:document>')
    return buf.getvalue()


def test_parse_text_and_docx():
    assert "refund window" in parse_document("a.txt", b"The refund window is 30 days.")
    text = parse_document("b.docx", _docx(["Retention policy", "Logs are kept 90 days."]))
    assert "Logs are kept 90 days." in text


def test_rejects_unknown_type():
    import pytest
    with pytest.raises(ValueError):
        parse_document("x.exe", b"MZ")


def test_store_chunks_search_and_delete(tmp_path):
    store = UploadStore(tmp_path / "u.db")
    n = store.add("policy.txt", ("Intro. " * 50 + "\n\nThe refund window is 30 days for annual plans.").encode())
    assert n >= 1
    hits = store.search("refund window annual", 3)
    assert hits and "30 days" in hits[0].text and hits[0].source == "uploads"
    assert store.records[hits[0].id].text == hits[0].text
    assert store.files()[0]["name"] == "policy.txt"
    store.delete("policy.txt")
    assert store.search("refund", 3) == [] and store.files() == []


def test_connector_adds_uploads_source_only_when_present(tmp_path):
    store = UploadStore(tmp_path / "u.db")
    conn = UploadsConnector(MockConnector(), store)
    assert "uploads" not in {s.name for s in conn.sources()}
    store.add("notes.md", b"# Notes\n\nThe launch date is 12 March.")
    names = {s.name for s in conn.sources()}
    assert "uploads" in names and {"docs", "tickets"} <= names
    rec = conn.search("uploads", "launch date", 2)[0]
    assert rec.id in conn.records and "12 March" in conn.records[rec.id].text
    assert conn.search("tickets", "login", 1)  # inner sources still work
