# Phase 9 (partial)
## Roles
super_admin: all. admin: all except roles.manage. moderator: users.read, audit.read, security.read.
premium_user and user (Standard): no admin permissions. PREMIUM_DAILY_AI_LIMIT optionally overrides DAILY_AI_LIMIT for premium.
Existing manager and support roles remain.

## Added
GET /admin/overview, /admin/security, /admin/users/{id}/activity; DELETE /admin/users/{id} (users.delete).
HTTP counters are per process and reset on restart. Alerts appear on the admin page only; nothing is sent.

## Install / upgrade
Back up first (`pg_dump -Fc "$DATABASE_URL" -f raad.dump`; restore: `pg_restore -d <empty-db-url> raad.dump`).
Then `pip install -r requirements.txt` and `alembic upgrade head` (0009, 0010). Practise on a copy of the database.

## Verification
Run here: tests/test_orchestrator.py, tests/test_monitoring.py, compile, JavaScript syntax.
NOT run: the rest of pytest (including test_platform_admin.py and test_login_throttle.py), migrations, browser UI, dependency audit.

## Not done
MFA; per-session logout listing by device; timed suspension and per-feature restrictions; IP blocking;
full endpoint-by-endpoint security/IDOR review; CSP; global request size limit; shared (multi-instance) rate limiting.

## Known weaknesses
Registration reveals whether an email exists. Access tokens stay valid up to 1 hour after single-session logout.
Tokens are kept in browser localStorage, so any XSS could read them. Dependencies are version ranges, not audited.
