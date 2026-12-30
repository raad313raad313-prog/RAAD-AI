"""Tools agents may use. Every query is scoped to the job's own user."""
from app import main as m
from app.orchestrator import Registry, Tool, calculate, current_time
from app.relevance import normalize, rank_memories

registry = Registry()


def search_memory(user_id, query):
    with m.SessionLocal() as db:
        rows = db.query(m.UserMemory).filter(m.UserMemory.user_id == user_id).order_by(m.UserMemory.id.desc())
        stored = [r.content for r in rows.limit(200)]
    return "\n".join(stored[i] for i in rank_memories(stored, query)) or "Nothing found"


def search_documents(user_id, query):
    from app import vector
    from app.extra import Document, best_chunks
    if vector.enabled():
        found = [(x["name"], x["text"]) for x in vector.search(user_id, query, 5, "document")]
    else:
        with m.SessionLocal() as db:
            docs = db.query(Document).filter(Document.user_id == user_id).all()
            found = [(name, text) for _, name, text in best_chunks(docs, query)]
    return "\n".join(f"[{name}] {text}" for name, text in found) or "Nothing found"


def search_knowledge(user_id, query):
    from app import knowledge
    with m.SessionLocal() as db:
        ids = [k.id for k in knowledge.readable(db, user_id) if k.owner_id == user_id]
        hits = knowledge.retrieve(db, user_id, 0, ids, query) if ids else []
    return "\n".join(f"[{h['document']}] {h['text']}" for h in hits or []) or "Nothing found"


def save_memory(user_id, content):
    with m.SessionLocal() as db:
        rows = db.query(m.UserMemory).filter(m.UserMemory.user_id == user_id).all()
        same = next((r for r in rows if normalize(r.content) == normalize(content)), None)
        if same:
            return f"Already saved as memory #{same.id}"
        if len(rows) >= 500:
            raise ValueError("Memory limit reached")
        row = m.UserMemory(user_id=user_id, content=content)
        db.add(row)
        db.commit()
        row_id = row.id
    with m.SessionLocal() as db:  # verify before reporting success
        if not db.get(m.UserMemory, row_id):
            raise RuntimeError("Memory was not saved")
    return f"Saved memory #{row_id}"


for spec in (
    Tool("calculator", "Arithmetic (+ - * / %)", {"expression": 200}, lambda uid, expression: calculate(expression)),
    Tool("current_time", "Current UTC time", {}, lambda uid: current_time()),
    Tool("search_memory", "Search the user's saved memories", {"query": 500}, search_memory),
    Tool("search_documents", "Search the user's documents", {"query": 500}, search_documents),
    Tool("search_knowledge", "Search the user's knowledge bases", {"query": 500}, search_knowledge),
    Tool("save_memory", "Save a fact to the user's memory", {"content": 1500}, save_memory, sensitive=True),
):
    registry.add(spec)
