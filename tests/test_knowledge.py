import pytest
from fastapi.testclient import TestClient

from app import knowledge
from app.main import app, _rate_windows


def test_extract_and_reject():
    assert knowledge.extract("a.csv", b"x,y\n1,2") == [(None, "x | y 1 | 2")]
    assert knowledge.extract("a.md", b"# Hi") == [(None, "# Hi")]
    for name, data in (("a.exe", b"x"), ("a.txt", b"\x00"), ("a.pdf", b"broken"), ("a.docx", b"broken")):
        with pytest.raises(Exception):
            knowledge.extract(name, data)


def test_private_documents_stay_private(monkeypatch):
    _rate_windows.clear()
    monkeypatch.setattr(knowledge, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    with TestClient(app) as c:
        def make(email):
            r = c.post("/auth/register", json={"name": "Test", "email": email, "password": "password123"}).json()
            return r["user"]["id"], {"Authorization": "Bearer " + r["access_token"]}
        (uid, a), (other, b) = make("kb1@x.io"), make("kb2@x.io")
        kb = c.post("/api/kb", headers=a, json={"name": "Mine"}).json()["id"]
        files = {"file": ("n.txt", b"The code word is heron.")}
        assert c.post(f"/api/kb/{kb}/documents", headers=a, files=files).json()["status"] == "ready"
        assert c.post(f"/api/kb/{kb}/documents", headers=a, files=files).status_code == 409
        assert c.post(f"/api/kb/{kb}/documents", headers=b, files=files).status_code == 404
        assert c.get("/api/kb", headers=b).json() == []
        with knowledge.m.SessionLocal() as db:
            hit = knowledge.retrieve(db, uid, 0, [kb], "code word?")[0]
            assert hit["document"] == "n.txt" and "heron" in hit["text"]
            with pytest.raises(Exception):
                knowledge.retrieve(db, other, 0, [kb], "code word?")


def test_docx_and_xlsx_extraction():
    import io
    from docx import Document
    from openpyxl import Workbook
    d, out = Document(), io.BytesIO()
    d.add_paragraph("heron")
    d.save(out)
    assert knowledge.extract("a.docx", out.getvalue()) == [(None, "heron")]
    book, out = Workbook(), io.BytesIO()
    book.active.append(["heron", 7])
    book.save(out)
    assert knowledge.extract("a.xlsx", out.getvalue()) == [(None, "Sheet: heron | 7")]


def test_oversize_and_embedding_failure(monkeypatch):
    _rate_windows.clear()

    def broken(texts):
        raise RuntimeError("sk-should-not-appear")
    monkeypatch.setattr(knowledge, "embed", broken)
    with TestClient(app) as c:
        r = c.post("/auth/register", json={"name": "Test", "email": "kb3@x.io", "password": "password123"}).json()
        h = {"Authorization": "Bearer " + r["access_token"]}
        kb = c.post("/api/kb", headers=h, json={"name": "Limits"}).json()["id"]
        url = f"/api/kb/{kb}/documents"
        res = c.post(url, headers=h, files={"file": ("a.txt", b"text")})
        assert res.json()["status"] == "failed" and "sk-should" not in res.text
        monkeypatch.setattr(knowledge, "MAX_BYTES", 3)
        assert c.post(url, headers=h, files={"file": ("b.txt", b"four")}).status_code == 413
