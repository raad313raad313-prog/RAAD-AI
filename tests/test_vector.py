import app.main as m  # embeddings mocked; Qdrant in local in-memory mode
from app import vector
from app.extra import Document


def test_index_isolation_update_delete(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", ":memory:")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(vector, "embed", lambda texts: [[t.count("a") + 1.0, t.count("b") + 1.0] for t in texts])
    monkeypatch.setattr(vector, "schedule", vector.sync)
    m.Base.metadata.create_all(m.engine)
    with m.SessionLocal() as db:
        users = [m.User(name="v", email=f"v{i}@vec.io", password_hash="x") for i in range(2)]
        db.add_all(users)
        db.commit()
        a, b = users[0].id, users[1].id
        doc = Document(user_id=a, name="f.txt", text="aaaa")
        db.add(doc)
        db.commit()
        assert [x["text"] for x in vector.search(a, "a")] == ["aaaa"]
        assert vector.search(b, "a") == []
        doc.text = "bbbb"
        db.commit()
        assert [x["text"] for x in vector.search(a, "b")] == ["bbbb"]
        db.delete(doc)
        db.commit()
        assert vector.search(a, "b") == []
