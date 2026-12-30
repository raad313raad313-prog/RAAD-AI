import asyncio

from app.context import fit_history, pick_agent, retrieval_query, with_idle_timeout


def msg(role, text):
    return {"role": role, "content": text}


def test_history_budget_keeps_newest_whole_turns():
    history = [msg("user", "a" * 10), msg("assistant", "b" * 10), msg("user", "c" * 10), msg("assistant", "d" * 10)]
    assert fit_history(history, 100) == (history, 0)
    assert fit_history(history, 30) == (history[2:], 2)


def test_oversized_latest_turn_is_shortened_not_dropped():
    history = [msg("user", "question"), msg("assistant", "A" * 500 + "Z" * 500)]
    kept, omitted = fit_history(history, 100)
    assert [m["role"] for m in kept] == ["user", "assistant"] and omitted == 0
    assert kept[1]["content"].startswith("A") and kept[1]["content"].endswith("Z")
    assert sum(len(m["content"]) for m in kept) < 120


def test_follow_up_uses_previous_question():
    history = [msg("user", "Explain Redis"), msg("assistant", "...")]
    assert "Explain Redis" in retrieval_query("why is that?", history)
    assert "Explain Redis" in retrieval_query("دا ولې؟", history)
    assert retrieval_query("Weather in Kabul", history) == "Weather in Kabul"


def test_agent_choice():
    agents = [{"id": 1, "name": "Coding Assistant", "category": "coding", "description": "Python bugs"},
              {"id": 2, "name": "Trading", "category": "trading", "description": "market analysis"}]
    assert pick_agent("fix my python code", agents) == 1
    assert pick_agent("hello there", agents) is None


def test_stream_idle_timeout():
    async def stream(delay):
        yield "a"
        await asyncio.sleep(delay)
        yield "b"

    async def read(delay):
        got = []
        try:
            async for x in with_idle_timeout(stream(delay), 0.05):
                got.append(x)
        except TimeoutError:
            got.append("timeout")
        return got

    assert asyncio.run(read(0)) == ["a", "b"]
    assert asyncio.run(read(1)) == ["a", "timeout"]
