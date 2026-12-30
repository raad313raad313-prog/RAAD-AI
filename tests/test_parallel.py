import asyncio
import app.main  # noqa: F401
from app import account, jobs


def test_independent_steps_run_in_parallel(monkeypatch):
    live, peak, seen = 0, 0, {}

    async def fake(messages, model):
        nonlocal live, peak
        system, user = messages[0]["content"], messages[1]["content"]
        if system.startswith("Break"):
            return '[{"agent":"coder","task":"a","after":[]},{"agent":"analyst","task":"b","after":[]},{"agent":"critic","task":"c","after":[1,2]}]'
        live += 1
        peak = max(peak, live)
        await asyncio.sleep(0.01)
        live -= 1
        seen[system.split()[3]] = user
        return "out"

    monkeypatch.setattr(jobs, "ask_ai", fake)
    monkeypatch.setattr(jobs, "update", lambda *a, **k: None)
    asyncio.run(jobs.execute(1, "goal", "m"))
    assert peak == 2
    assert "[coder] out" in seen["critic"] and "[analyst] out" in seen["critic"]
