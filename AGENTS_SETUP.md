# Managed agents

Run `alembic upgrade head` (0007), add a provider and model, then create an agent in `/admin-panel`.
New agents are off and private. Grant access with `PUT /admin/agents/{id}/access` `{"user_ids": [..]}` or make it public.
Users call `GET /api/my-agents`, `POST /api/my-agents/{id}/run` `{"message": ".."}` and `DELETE /api/my-agents/{id}/history`.
Agents have no tools, including web search.
