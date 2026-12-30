"""Request counters and alert rules. Standard library only."""
from collections import Counter

counts = Counter()


def note(status):
    counts["requests"] += 1
    if status >= 500:
        counts["server_errors"] += 1
    elif status in (401, 403):
        counts["denied"] += 1
    elif status == 429:
        counts["rate_limited"] += 1


def alerts(last_hour, last_day):
    """Arguments map event kind -> count."""
    found = []
    if last_hour.get("login_failed", 0) >= 20:
        found.append("Many failed logins in the last hour")
    if last_day.get("login_locked", 0):
        found.append("Login lockouts occurred")
    if last_day.get("refresh_reuse", 0):
        found.append("A refresh token was reused (possible theft)")
    if last_day.get("login_after_failures", 0):
        found.append("Successful login after repeated failures")
    if last_hour.get("access_denied", 0) >= 10:
        found.append("Repeated permission denials in the last hour")
    if last_day.get("login_new_device", 0):
        found.append("Sign-ins from new devices")
    return found
