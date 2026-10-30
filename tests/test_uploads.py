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


def _png(size=(300, 200), color=(255, 255, 255)):
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", size, color).save(b, "PNG"); return b.getvalue()


def test_image_upload_is_transcribed_and_kept_for_jev(tmp_path):
    import base64
    from PIL import Image
    store = UploadStore(tmp_path / "u.db")
    seen = {}

    def transcribe(b64):
        seen["b64"] = b64
        return "Whiteboard: release freeze starts 1 December."

    n = store.add("board.png", _png(), transcribe=transcribe)
    assert n == 1
    hit = store.search("release freeze", 2)[0]
    assert "1 December" in hit.text
    img = Image.open(io.BytesIO(base64.b64decode(store.image_for(hit.id))))
    assert min(img.size) >= 1024 and img.format == "PNG"  # upscaled so Jev can read it
    assert seen["b64"]


def test_image_upload_without_transcriber_is_rejected(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        UploadStore(tmp_path / "u.db").add("x.jpg", _png())


def test_scoring_attaches_image_assets_to_jev(tmp_path):
    from datetime import date
    from cse.config import Settings
    from cse.jev import FakeJev
    from cse.scoring import score_evidence
    from cse.trace import Trace
    store = UploadStore(tmp_path / "u.db")
    store.add("board.png", _png(), transcribe=lambda b: "release freeze 1 December")
    rec = store.search("freeze", 1)[0]
    jev = FakeJev(lambda n, q: {"type": "score", "score": 2.0})
    score_evidence(jev, "when is the freeze", [rec], {}, Settings(), date(2026, 10, 30), Trace("q"),
                   image_for=store.image_for)
    assert "img0" in jev.assets[-1]
    assert "img0" in jev.calls[-1][1]["rel_0"]["instructions"]


def test_scanned_pdf_is_read_page_by_page(tmp_path, monkeypatch):
    from pathlib import Path
    pdf = Path("/home/vinay/Downloads/G1.pdf")
    import pytest
    if not pdf.exists():
        pytest.skip("sample scanned PDF not available")
    store = UploadStore(tmp_path / "u.db")
    monkeypatch.setattr('cse.uploads.local_ocr', lambda _: '')
    pages = []

    def transcribe(b64):
        pages.append(b64)
        return f"Page text number {len(pages)} about context selection"

    n = store.add("G1.pdf", pdf.read_bytes(), transcribe=transcribe)
    assert len(pages) == 5 and n >= 5
    assert "Page 3" in store.search("context selection", 10)[2].text or any("Page 3" in r.text for r in store.search("context selection", 10))


def test_search_brings_the_following_chunk_with_a_heading(tmp_path):
    store = UploadStore(tmp_path / "u.db")
    text = ("Intro about the engine. " * 35 + "Core requirements\n\n" +
            "Work with three sources. Rank them by the question. Score evidence on four factors. " * 8)
    store.add("brief.txt", text.encode())
    ids = [r.id for r in store.search("core requirements engine", 4)]
    assert ids[0] == "U-brief-1" and "U-brief-2" in ids


def test_scanned_pdf_uses_local_ocr_when_vision_returns_nothing(tmp_path, monkeypatch):
    from pathlib import Path
    import pytest
    from cse import uploads
    pdf = Path('/home/vinay/Downloads/G1.pdf')
    if not pdf.exists():
        pytest.skip('sample scanned PDF not available')
    monkeypatch.setattr(uploads, 'local_ocr', lambda data: 'Context selection challenge. Documents, conversations and tickets.')
    store = UploadStore(tmp_path / 'ocr.db')
    assert store.add('G1.pdf', pdf.read_bytes(), transcribe=lambda _: '') >= 5
    assert store.search('context selection', 3)


def test_ocr_failure_preserves_existing_upload(tmp_path, monkeypatch):
    from pathlib import Path
    import pytest
    from cse import uploads
    pdf = Path('/home/vinay/Downloads/G1.pdf')
    if not pdf.exists():
        pytest.skip('sample scanned PDF not available')
    store = UploadStore(tmp_path / 'ocr.db')
    monkeypatch.setattr(uploads, 'local_ocr', lambda _: '')
    store.add('G1.pdf', pdf.read_bytes(), transcribe=lambda _: 'Existing readable content')
    with pytest.raises(ValueError, match='page'):
        store.add('G1.pdf', pdf.read_bytes(), transcribe=lambda _: '')
    assert store.search('Existing readable content', 3)
