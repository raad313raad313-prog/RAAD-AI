"""TOTP (RFC 6238), recovery codes and CSRF tokens. Standard library only."""
import base64
import hashlib
import hmac
import secrets
import struct

PLACEHOLDER = "cookie-session-placeholder"  # what browser scripts see instead of a token


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = digest[-1] & 15
    return f"{(int.from_bytes(digest[at:at + 4], 'big') & 0x7fffffff) % 1000000:06d}"


def match_step(secret, code, now, last_step):
    """The 30 s step the code belongs to (one step of drift), or None. Used steps never match again."""
    current = int(now // 30)
    for step in (current - 1, current, current + 1):
        if step > last_step and hmac.compare_digest(totp(secret, step).encode(), code.encode()):
            return step
    return None


def recovery_codes():
    return [secrets.token_hex(8) for _ in range(10)]


def code_hash(code):
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


def csrf_token(secret, access_token):
    return hmac.new(("csrf:" + secret).encode(), access_token.encode(), hashlib.sha256).hexdigest()
