"""Request size limit, request logging and configuration checks. Standard library only."""
import json
import logging
import time
import uuid

logger = logging.getLogger("raad_ai.request")
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; img-src 'self' data: blob: https:; media-src 'self' data: blob:; "
       "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")


async def reply_413(send):
    await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": b'{"detail":"Request is too large"}'})


class BodyLimit:
    def __init__(self, app, limit):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length")
        if length is not None:
            if not length.isdigit() or int(length) > self.limit:
                return await reply_413(send)
            return await self.app(scope, receive, send)
        if scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        messages, size = [], 0  # chunked upload: read up to the limit, then replay
        while True:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            if size > self.limit:
                return await reply_413(send)
            if message["type"] != "http.request" or not message.get("more_body"):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()
        await self.app(scope, replay, send)


class RequestLog:
    """One JSON line per request. Never logs query strings, headers or bodies."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid, start, status = uuid.uuid4().hex[:12], time.monotonic(), 500

        async def tagged(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message = {**message, "headers": [*message.get("headers", []), (b"x-request-id", rid.encode())]}
            await send(message)
        try:
            await self.app(scope, receive, tagged)
        finally:
            route = getattr(scope.get("route"), "path", None)  # template, so ids are not logged
            logger.info(json.dumps({"request_id": rid, "method": scope["method"], "route": route or "unmatched",
                                    "status": status, "ms": round((time.monotonic() - start) * 1000, 1)}))


def config_problems(env):
    """Warnings for unsafe production settings. Values are never included."""
    if env.get("APP_ENV", "").lower() != "production":
        return []
    found = []
    if len(env.get("JWT_SECRET_KEY", "")) < 32:
        found.append("JWT_SECRET_KEY should be at least 32 characters")
    if not env.get("PROVIDER_ENCRYPTION_KEY"):
        found.append("PROVIDER_ENCRYPTION_KEY is not set: MFA and stored providers will not work")
    if env.get("COOKIE_SECURE", "true").lower() == "false":
        found.append("COOKIE_SECURE=false sends sign-in cookies over plain HTTP")
    if "*" in env.get("CORS_ORIGINS", ""):
        found.append("CORS_ORIGINS must list exact origins, not *")
    if not env.get("REDIS_URL"):
        found.append("REDIS_URL is not set: rate limits are per process")
    return found
