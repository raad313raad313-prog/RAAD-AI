from app.advanced import AGENTS, AgentRequest

def test_twelve_specialist_agents_exist_and_ids_are_unique():
    assert len(AGENTS) == 12
    assert len({a["id"] for a in AGENTS}) == 12
    assert all(a["name"] and a["focus"] for a in AGENTS)

def test_agent_request_bounds():
    req = AgentRequest(task="Explain a task", agent_ids=["researcher", "analyst"])
    assert req.task == "Explain a task"
    assert len(req.agent_ids) == 2
