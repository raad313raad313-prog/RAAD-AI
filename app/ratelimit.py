"""Fixed one-minute windows in Redis, shared by all instances; per-process fallback if Redis is down."""
import logging
import os
import time
from collections import defaultdict, deque

logger = logging.getLogger("raad_ai.ratelimit")
windows = defaultdict(deque)
SCRIPT = "local n=redis.call('INCR',KEYS[1]) if n==1 then redis.call('EXPIRE',KEYS[1],60) end return n"
_client, _down_until = None, 0


def classify(path):
    """(bucket, requests per minute)."""
    if path == "/auth/login":
        return "login", 12
    if path == "/auth/register":
        return "register", 8
    if path.startswith("/auth/mfa"):
        return "mfa", 20
    if path in ("/auth/forgot", "/auth/reset", "/auth/password", "/auth/resend-verification", "/auth/verify"):
        return "account", 6
    if path.startswith("/api/images/"):
        return "images", 20
    # Exact paths only: status polling and chat lists must not use up the AI allowance.
    if path in ("/chat", "/chat/stream", "/api/agents/run", "/api/jobs", "/api/browser"):
        return "ai", 60
    return "general", 120


def local(key, limit):
    now, window = time.monotonic(), windows[key]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        return False
    window.append(now)
    return True


def connect():
    global _client
    url = os.getenv("REDIS_URL")
    if url and _client is None:
        from redis.asyncio import Redis
        _client = Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
    return _client


async def allow(who, path, client=None):
    global _down_until
    bucket, limit = classify(path)
    key = f"raad:rl:{bucket}:{who}"
    try:
        client = client or (connect() if time.monotonic() >= _down_until else None)
        if client:
            return await client.eval(SCRIPT, 1, key) <= limit
    except Exception:
        logger.warning("Redis rate limiter unavailable; limiting per process for 30 s")
        _down_until = time.monotonic() + 30
    return local(key, limit)
