import io
import os
import shutil
import subprocess
import sys
import time
import pytest
from app import main as m, jobs, worker


def make_job():
    m.Base.metadata.create_all(m.engine)
    with m.SessionLocal() as db:
        user = m.User(name="w", email=f"w{time.time_ns()}@x.io", password_hash="x")
        db.add(user)
        db.commit()
        job = jobs.Job(user_id=user.id, task="goal", status="queued")
        db.add(job)
        db.commit()
        return job.id


def status(job_id):
    with m.SessionLocal() as db:
        return db.get(jobs.Job, job_id).status


def test_agent_task_completes_and_respects_cancel(monkeypatch):  # AI mocked, no Redis
    async def fake(messages, model):
        return "ok"
    monkeypatch.setattr(jobs, "ask_ai", fake)
    done, cancelled = make_job(), make_job()
    jobs.update(cancelled, status="cancelled")
    worker.agent_task.run(done, "m")
    worker.agent_task.run(cancelled, "m")
    jobs.update(cancelled, status="completed")
    assert (status(done), status(cancelled)) == ("completed", "cancelled")


@pytest.mark.skipif(not shutil.which("redis-server"), reason="redis-server missing")
def test_real_redis_and_worker_run_ocr(monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    url = "redis://127.0.0.1:6399/0"
    monkeypatch.setenv("REDIS_URL", url)
    worker.celery.conf.update(broker_url=url, result_backend=url)
    procs = [subprocess.Popen(["redis-server", "--port", "6399", "--save", ""], stdout=subprocess.DEVNULL)]
    try:
        time.sleep(1)
        procs.append(subprocess.Popen([sys.executable, "-m", "celery", "-A", "app.worker.celery", "worker",
                                       "--pool=solo"], env=dict(os.environ)))
        out = io.BytesIO()
        Image.new("RGB", (200, 100), "white").save(out, "PNG")
        assert worker.read_in_worker("a.png", out.getvalue())["text"] == ""
    finally:
        for p in reversed(procs):
            p.terminate()
            p.wait(timeout=20)
