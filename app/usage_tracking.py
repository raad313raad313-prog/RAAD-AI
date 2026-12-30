"""Per-request token recording. Cost is stored only when the provider reports it."""
import contextvars
import logging

logger = logging.getLogger("raad_ai.usage")
current_user = contextvars.ContextVar("usage_user", default=None)
agent_params = contextvars.ContextVar("agent_params", default=None)
recorder = None  # set by app.main, which owns the database


def record(model, usage):
    run = agent_params.get()
    if run is not None and usage:
        run["prompt"] += usage.get("prompt_tokens") or 0
        run["completion"] += usage.get("completion_tokens") or 0
    user_id = current_user.get()
    if not (usage and user_id and recorder):
        return
    try:
        recorder(user_id, model, usage)
    except Exception:
        logger.exception("Could not record token usage")
