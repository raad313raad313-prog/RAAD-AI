import time
from fastapi.testclient import TestClient
from app.main import app, _rate_windows
from app import account, jobs


def test_plan_execute_cancel_and_verification(monkeypatch):
    mails = []
    monkeypatch.setattr(account, "send_mail", lambda to, body: mails.append(body))
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "true")

    async def fake(messages, model):
        if "Break the task" in messages[0]["content"]:
            return '[{"agent":"coder","task":"a"},{"agent":"critic","task":"b"}]'
        if "slow" in messages[1]["content"]:
            import asyncio
            await asyncio.sleep(30)
        return "ok"
    monkeypatch.setattr(jobs, "ask_ai", fake)
    _rate_windows.clear()
    with TestClient(app) as c:
        r = c.post("/auth/register", json={"name": "Test", "email": "j@x.io", "password": "password123"}).json()
        h = {"Authorization": "Bearer " + r["access_token"]}
        assert c.post("/api/jobs", headers=h, json={"task": "build"}).status_code == 403
        assert c.post("/auth/verify", json={"token": mails[0].split("#verify=")[1]}).status_code == 200

        def wait(job_id):
            for _ in range(100):
                data = c.get(f"/api/jobs/{job_id}", headers=h).json()
                if data["status"] != "running":
                    return data
                time.sleep(0.05)
        done = wait(c.post("/api/jobs", headers=h, json={"task": "build"}).json()["id"])
        assert done["status"] == "completed" and "step 2/2: critic" in done["log"]
        slow = c.post("/api/jobs", headers=h, json={"task": "slow task"}).json()["id"]
        time.sleep(0.2)
        c.post(f"/api/jobs/{slow}/cancel", headers=h)
        assert wait(slow)["status"] == "cancelled"
        assert c.get("/admin/stats", headers=h).status_code == 403
    _rate_windows.clear()
