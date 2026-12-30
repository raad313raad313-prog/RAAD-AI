import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
import app.main as m
from app import browser, jobs


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/", "http://169.254.169.254/",
                                 "http://10.0.0.1/", "http://[::1]/", "http://localhost/"])
def test_private_targets_blocked(url):
    with pytest.raises(ValueError):
        browser.check_url(url)


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/r":
            self.send_response(302)
            self.send_header("Location", "http://10.0.0.1/")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<button onclick=\"document.body.append('CLICKED')\">Go</button>")

    def log_message(self, *a):
        pass


@pytest.mark.skipif(not os.getenv("TEST_CHROMIUM"), reason="Chromium missing")
def test_real_browser_approval_and_redirect(monkeypatch):  # real Chromium and proxy, AI mocked
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    real = browser.public_address
    monkeypatch.setattr(browser, "public_address", lambda h, p: h if h == "127.0.0.1" else real(h, p))
    monkeypatch.setenv("CHROMIUM_PATH", os.environ["TEST_CHROMIUM"])
    steps = iter([{"action": "goto", "url": url}, {"action": "click", "n": 0}, {"action": "scroll"},
                  {"action": "goto", "url": url + "/r"}, {"action": "done", "summary": "ok"}])
    seen, asked = [], []

    async def fake(messages, model):
        seen.append(messages[1]["content"])
        return json.dumps(next(steps))

    async def approve(job_id, text):
        asked.append(text)
        return True

    monkeypatch.setattr(browser, "ask_ai", fake)
    monkeypatch.setattr(browser, "approval", approve)
    m.Base.metadata.create_all(m.engine)
    with m.SessionLocal() as db:
        user = m.User(name="b", email="b@browser.io", password_hash="x")
        db.add(user)
        db.commit()
        job = jobs.Job(user_id=user.id, kind="browser", task="t", status="running")
        db.add(job)
        db.commit()
        job_id, user_id = job.id, user.id
    asyncio.run(browser.browse(job_id, "t", "m"))
    server.shutdown()
    with m.SessionLocal() as db:
        done = db.get(jobs.Job, job_id)
        assert done.status == "completed" and url in done.result, done.log
        assert db.get(browser.Shot, job_id).image
        with pytest.raises(Exception):
            jobs.own_job(db, job_id, user_id + 999)
    assert asked and "CLICKED" in seen[2]
    assert seen[-1].endswith("Text: ")  # redirect to a private address returned nothing
