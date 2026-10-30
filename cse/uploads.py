"""User-uploaded documents as an extra searchable source ("uploads").

Files are parsed to text, split into paragraph chunks, stored in SQLite with
FTS5, and exposed through `UploadsConnector`, which adds the "uploads" source to
any dataset's connector. Each chunk is a Record the engine can score and cite.
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import re
import sqlite3
import threading
import zipfile
from collections.abc import Mapping
from pathlib import Path

from cse.search import BM25Index, tokenize
from cse.types import Record, Source

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED = {".txt", ".md", ".csv", ".json", ".log", ".pdf", ".docx"} | IMAGES
MIN_IMAGE_SIDE = 1024  # Jev rejects small images and misreads small text
MAX_IMAGE_SIDE = 2048
MAX_BYTES = 20_000_000
CHUNK_CHARS = 900


def parse_document(name: str, data: bytes) -> str:
    """Plain text from an uploaded file. Raises ValueError for unsupported or unreadable files."""
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError(f"unsupported file type {ext or '(none)'}; use {', '.join(sorted(ALLOWED))}")
    if len(data) > MAX_BYTES:
        raise ValueError("file is larger than 20 MB")
    if ext in IMAGES:
        raise ValueError("images are read by a vision model; upload them through the app")
    if ext == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            return "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # malformed PDFs raise many different errors
            raise ValueError(f"could not read PDF: {exc}") from exc
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ValueError("could not read Word document") from exc
        paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
        return "\n\n".join(re.sub(r"<[^>]+>", "", p) for p in paragraphs)
    return data.decode("utf-8", "replace")


def normalize_image(data: bytes) -> bytes:
    """PNG, RGB, shortest side at least MIN_IMAGE_SIDE, longest at most MAX_IMAGE_SIDE."""
    from PIL import Image, UnidentifiedImageError

    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("could not read the image") from exc
    w, h = img.size
    scale = max(MIN_IMAGE_SIDE / min(w, h), 1.0)
    scale = min(scale, MAX_IMAGE_SIDE / max(w * scale, h * scale) * scale) if max(w, h) * scale > MAX_IMAGE_SIDE else scale
    if scale != 1.0:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


def local_ocr(data: bytes) -> str:
    """Read text locally when Tesseract is installed; no provider credentials needed."""
    import subprocess
    try:
        result = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng'], input=data,
                                capture_output=True, check=True, timeout=45)
        return result.stdout.decode('utf-8', 'replace').strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def read_scanned_pdf(data: bytes, transcribe=None, max_pages: int = 30) -> list[str]:
    """Preserve native text; OCR scanned pages locally, with optional vision fallback."""
    import subprocess
    import tempfile
    from pypdf import PdfReader

    try:
        texts = [(page.extract_text() or '').strip() for page in PdfReader(io.BytesIO(data)).pages]
    except Exception as exc:
        raise ValueError('could not read PDF; check that it is valid and not password-protected') from exc
    if all(texts):
        return texts
    if len(texts) > max_pages:
        raise ValueError(f'scanned PDFs support up to {max_pages} pages; split this PDF before uploading')

    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp, "in.pdf")
        pdf.write_bytes(data)
        try:
            subprocess.run(["pdftoppm", "-png", "-r", "160", "-l", str(max_pages), str(pdf), str(Path(tmp, "p"))],
                           check=True, capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError('scanned PDF rendering is unavailable; install Poppler (pdftoppm) and retry') from exc
        pages = sorted(Path(tmp).glob('p-*.png'), key=lambda path: int(path.stem.split('-')[-1]))
        if len(pages) != len(texts):
            raise ValueError('not all PDF pages could be rendered; no content was saved')
        for index, page in enumerate(pages):
            if texts[index]:
                continue
            image = page.read_bytes()
            text = local_ocr(image)
            if not text and transcribe is not None:
                text = transcribe(base64.b64encode(normalize_image(image)).decode()) or ''
            if not text.strip():
                raise ValueError(f'could not read page {index + 1}; local OCR and vision returned no text. Check the scan or OCR installation')
            texts[index] = text
        return texts


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Group paragraphs into chunks of about `size` characters."""
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    chunks, current = [], ""
    for p in filter(None, paragraphs):
        while len(p) > size:  # a single huge paragraph is split on its own
            chunks.append(p[:size])
            p = p[size:]
        if current and len(current) + len(p) + 1 > size:
            chunks.append(current)
            current = p
        else:
            current = f"{current} {p}".strip()
    if current:
        chunks.append(current)
    return chunks


class UploadStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, file TEXT, n INTEGER, text TEXT, added TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(id UNINDEXED, file, text);
            CREATE TABLE IF NOT EXISTS images(file TEXT PRIMARY KEY, png BLOB);
            """
        )
        self.records = _Records(self)

    def add(self, name: str, data: bytes, transcribe=None) -> int:
        """Store a document. Images need `transcribe(png_base64) -> text` (a vision model)."""
        name = Path(name).name[:200] or "upload.txt"
        if len(data) > MAX_BYTES:
            raise ValueError('file is larger than 20 MB')
        png = None
        if Path(name).suffix.lower() in IMAGES:
            png = normalize_image(data)
            text = local_ocr(png)
            if not text and transcribe is not None:
                text = transcribe(base64.b64encode(png).decode())
            if not text or not text.strip():
                raise ValueError("no readable content found in the image")
            chunks = [f"Image transcript: {c}" for c in chunk_text(text)]
        elif Path(name).suffix.lower() == '.pdf':
            chunks = [f'Page {n}: {chunk}' for n, text in enumerate(read_scanned_pdf(data, transcribe), 1)
                      for chunk in chunk_text(text)]
        else:
            chunks = chunk_text(parse_document(name, data))
        if not chunks:
            raise ValueError("no readable text found in the file")
        self.delete(name)  # re-uploading a file replaces it
        stem = re.sub(r"[^A-Za-z0-9]+", "-", Path(name).stem).strip("-")[:40] or "doc"
        today = dt.date.today().isoformat()
        with self.lock, self.db:
            if png is not None:
                self.db.execute("INSERT OR REPLACE INTO images VALUES (?,?)", (name, png))
            for i, text in enumerate(chunks, 1):
                cid = f"U-{stem}-{i}"
                self.db.execute("INSERT OR REPLACE INTO chunks VALUES (?,?,?,?,?)", (cid, name, i, text, today))
                self.db.execute("INSERT INTO chunks_fts VALUES (?,?,?)", (cid, name, text))
        return len(chunks)

    def delete(self, name: str) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM chunks WHERE file = ?", (name,))
            self.db.execute("DELETE FROM chunks_fts WHERE file = ?", (name,))
            self.db.execute("DELETE FROM images WHERE file = ?", (name,))

    def files(self) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT file, COUNT(*), MIN(added) FROM chunks GROUP BY file ORDER BY MIN(added), file").fetchall()
        return [{"name": f, "chunks": n, "added": a} for f, n, a in rows]

    def document_records(self, name: str) -> list[Record]:
        with self.lock:
            rows = self.db.execute('SELECT * FROM chunks WHERE file = ? ORDER BY n', (name,)).fetchall()
        return [self._record(row) for row in rows]

    def _record(self, row) -> Record:
        cid, file, n, text, added = row
        return Record(id=cid, source="uploads", text=f"{file} (part {n}): {text}",
                      date=dt.date.fromisoformat(added), kind="upload", topic=f"upload:{file}")

    def get(self, cid: str) -> Record | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM chunks WHERE id = ?", (cid,)).fetchone()
        return self._record(row) if row else None

    def search(self, query: str, k: int) -> list[Record]:
        terms = [t for t in tokenize(query) if t.isalnum()]
        if not terms:
            return []
        match = " OR ".join(f'"{t}"' for t in terms)
        with self.lock:
            rows = self.db.execute(
                "SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id = f.id WHERE chunks_fts MATCH ? "
                "ORDER BY bm25(chunks_fts) LIMIT ?", (match, k)).fetchall()
        hits = [self._record(r) for r in rows]
        # A heading often ends one chunk while its content starts the next: bring the next chunk along.
        out, seen = [], set()
        for rec in hits:
            for r in (rec, self._next(rec.id)):
                if r is not None and r.id not in seen and len(out) < k + 2:
                    out.append(r)
                    seen.add(r.id)
        return out

    def _next(self, cid: str) -> Record | None:
        with self.lock:
            row = self.db.execute("SELECT n.* FROM chunks c JOIN chunks n ON n.file = c.file AND n.n = c.n + 1 "
                                  "WHERE c.id = ?", (cid,)).fetchone()
        return self._record(row) if row else None

    def image_for(self, cid: str) -> str | None:
        """Base64 PNG of the original image behind an upload chunk, if it came from an image."""
        with self.lock:
            row = self.db.execute("SELECT i.png FROM chunks c JOIN images i ON i.file = c.file WHERE c.id = ?",
                                  (cid,)).fetchone()
        return base64.b64encode(row[0]).decode() if row else None

    def count(self) -> int:
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]


def select_uploaded_document(query: str, files: list[dict]) -> tuple[dict | None, str | None]:
    """Resolve explicit attachment references before looking in unrelated datasets."""
    lower = query.lower()
    named = [file for file in files if file['name'].lower() in lower]
    reference = re.search(r'\b[\w-]+\.(?:pdf|docx|txt|md|csv|json|png|jpg|jpeg|webp)\b', query, re.I)
    refers = re.search(r'\b(?:(?:the|this|that|my|uploaded|attached)\s+(?:pdf|file|document|attachment)|(?:uploaded|attached)\s+\w+\s+(?:file|document))\b', lower)
    refers = refers or re.search(r'\b(?:briefing|summary|summari[sz]e|overview)\b.*\b(?:pdf|file|document)\b', lower)
    if not named and not reference and not refers:
        return None, None
    candidates = named or files
    if reference and not named:
        candidates = [file for file in files if file['name'].lower().endswith(reference[0].lower())]
    elif re.search(r'\bpdf\b', lower) and not named:
        candidates = [file for file in files if file['name'].lower().endswith('.pdf')]
    if not candidates:
        label = reference[0] if reference else 'the PDF' if re.search(r'\bpdf\b', lower) else 'the file'
        return None, f'Upload {label} first, then ask about it. No matching uploaded document is available.'
    if len(candidates) > 1:
        return None, 'Which uploaded document should I use? ' + ', '.join(file['name'] for file in candidates)
    return candidates[0], None


class UploadedDocumentConnector:
    """Request-local snapshot of the chosen file, isolated from the selected dataset."""
    def __init__(self, store: UploadStore, name: str, summary: bool = False):
        records = store.document_records(name)
        self.records = {record.id: record for record in records}
        self.name, self.summary = name, summary
        self.required_record_ids = frozenset(self.records) if summary else frozenset()
        self._index = BM25Index(records)
        self._images = {record.id: image for record in records if (image := store.image_for(record.id))}

    def sources(self):
        return [Source(name='uploads', description=f'Uploaded document {self.name}, {len(self.records)} parts. The user is asking about this file.',
                       record_types=['upload'], authority_prior=0.85)]

    def search(self, source, query, k):
        if source != 'uploads':
            return []
        return list(self.records.values())[:k] if self.summary else self._index.search(query, k)

    def image_for(self, record_id):
        return self._images.get(record_id)


class _Records(Mapping):
    """Read-only id -> Record lookup over the store."""

    def __init__(self, store: UploadStore) -> None:
        self.store = store

    def __getitem__(self, cid):
        rec = self.store.get(cid)
        if rec is None:
            raise KeyError(cid)
        return rec

    def __iter__(self):
        with self.store.lock:
            ids = [r[0] for r in self.store.db.execute("SELECT id FROM chunks")]
        return iter(ids)

    def __len__(self):
        return self.store.count()


class _MergedRecords(Mapping):
    def __init__(self, inner, uploads) -> None:
        self.inner, self.uploads = inner, uploads

    def __getitem__(self, key):
        if isinstance(key, str) and key.startswith("U-"):
            return self.uploads[key]
        return self.inner[key]

    def __contains__(self, key):
        return key in self.uploads if isinstance(key, str) and key.startswith("U-") else key in self.inner

    def __iter__(self):
        yield from self.inner
        yield from self.uploads

    def __len__(self):
        return len(self.inner) + len(self.uploads)


class UploadsConnector:
    """Wraps a dataset connector and adds the "uploads" source when documents exist."""

    def __init__(self, inner, store: UploadStore) -> None:
        self.inner = inner
        self.store = store
        self.records = _MergedRecords(getattr(inner, "records", {}), store.records)

    def __getattr__(self, name):  # path, data_dir, connect, ... come from the dataset connector
        return getattr(self.inner, name)

    def sources(self) -> list[Source]:
        out = list(self.inner.sources())
        files = self.store.files()
        if files:
            names = ", ".join(f["name"] for f in files[:8])
            out.append(Source(name="uploads", description=f"Documents the user uploaded: {names}. "
                              "Policies, notes, reports or specs provided directly by the user.",
                              record_types=["upload"], authority_prior=0.85))
        return out

    def image_for(self, record_id: str) -> str | None:
        return self.store.image_for(record_id) if str(record_id).startswith("U-") else None

    def search(self, source: str, query: str, k: int) -> list[Record]:
        if source == "uploads":
            return self.store.search(query, k)
        return self.inner.search(source, query, k)
