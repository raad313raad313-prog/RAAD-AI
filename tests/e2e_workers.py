"""Real uvicorn + Redis + Celery worker; the AI provider is a local fake. Run: python tests/e2e_workers.py"""
import io, json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import httpx, sqlite3
from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont


class AI(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())

    def log_message(self, *a):
        pass


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 8765), AI).serve_forever, daemon=True).start()
db = tempfile.mktemp()
old = sqlite3.connect(db)  # pre-migration jobs table, to test the upgrade
old.execute("CREATE TABLE agent_jobs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, task TEXT NOT NULL, status VARCHAR(20) NOT NULL, log TEXT NOT NULL, result TEXT NOT NULL)")
old.commit()
old.close()
env = dict(os.environ, DATABASE_URL="sqlite:///" + db, JWT_SECRET_KEY="e2e" * 20, REDIS_URL="redis://127.0.0.1:6398/0",
           AI_BASE_URL="http://127.0.0.1:8765/v1", AI_API_KEY="fake", OPENROUTER_API_KEY="fake", ADMIN_USER_IDS="1", PYTHONPATH=".")
py = [sys.executable, "-m"]
quiet = dict(env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
subprocess.run(py + ["alembic", "upgrade", "head"], check=True, **quiet)
procs = [subprocess.Popen(["redis-server", "--port", "6398", "--save", ""], **quiet)]
try:
    procs.append(subprocess.Popen(py + ["uvicorn", "app.main:app", "--port", "8766"], **quiet))
    time.sleep(3)
    c = httpx.Client(base_url="http://127.0.0.1:8766", timeout=60)
    r = c.post("/auth/register", json={"name": "E2E", "email": "e@x.io", "password": "password123"}).json()
    c.headers["Authorization"] = "Bearer " + r["access_token"]
    queued = c.post("/api/jobs", json={"task": "cancel me"}).json()["id"]  # no worker yet
    c.post(f"/api/jobs/{queued}/cancel")
    procs.append(subprocess.Popen(py + ["celery", "-A", "app.worker.celery", "worker", "--concurrency=2"], **quiet))

    def wait(job_id):
        for _ in range(90):
            j = c.get(f"/api/jobs/{job_id}").json()
            if j["status"] not in ("queued", "running"):
                return j
            time.sleep(1)
        raise AssertionError("timeout")

    failed = []

    def check(label, ok, detail=""):
        if not ok:
            failed.append(label)
        print("PASS" if ok else "FAIL", label, "" if ok else detail)

    j = wait(c.post("/api/jobs", json={"task": "say ok"}).json()["id"])
    check("agent job", j["status"] == "completed" and j["progress"] == 100 and j["finished_at"], j)
    d, x, i = io.BytesIO(), io.BytesIO(), io.BytesIO()
    doc = Document(); doc.add_paragraph("hello docx"); doc.save(d)
    wb = Workbook(); wb.active.append(["hello", 5]); wb.save(x)
    img = Image.new("RGB", (900, 200), "white")
    ImageDraw.Draw(img).text((40, 60), "TOTAL 4821", fill="black", font=ImageFont.load_default(size=60)); img.save(i, "PNG")
    for name, buf in (("a.docx", d), ("a.xlsx", x), ("a.png", i), ("scan.pdf", None)):
        if buf is None:
            buf = io.BytesIO(); img.save(buf, "PDF")
        j = wait(c.post("/api/documents/jobs", files={"file": (name, buf.getvalue())}).json()["id"])
        check(name, j["status"] == "completed" and j["progress"] == 100, j)
    j = wait(c.post("/api/documents/jobs", files={"file": ("bad.docx", b"junk")}).json()["id"])
    check("bad file fails", j["status"] == "failed", j)
    check("sync upload via worker", c.post("/api/documents", files={"file": ("b.docx", d.getvalue())}).status_code == 200)
    check("cancelled stays cancelled", c.get(f"/api/jobs/{queued}").json()["status"] == "cancelled")
    check("admin jobs", c.get("/admin/jobs").json()["total"] == 7)
finally:
    for p in reversed(procs):
        p.terminate()
        p.wait(timeout=30)
sys.exit(1 if failed else 0)
