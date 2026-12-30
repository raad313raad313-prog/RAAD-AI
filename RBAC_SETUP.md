# RBAC setup

1. Back up the database, then run `alembic upgrade head` (adds `roles`, `role_permissions`, `user_roles`). Existing accounts remain Regular Users.
2. Register your account, then on the server run `python -m app.grant_super_admin you@example.com`.
3. Open `/admin-panel`.

`ADMIN_USER_IDS` still works and counts as Super Admin. Remove it after step 2; while set, those users cannot be demoted.

Roles: super_admin (all), admin (all but roles.manage), manager (read users, jobs, voice, statistics), support (read users, jobs), user (none).
Permissions are defined in `app/rbac.py`. Custom roles are managed through `POST/PUT/DELETE /admin/roles` with `{"name", "permissions"}`.

User management now includes name/email search, active/disabled and role filters, pagination, active refresh-session counts, and per-account session revocation. Revoking sessions increments the account token version, invalidating all its access and refresh tokens; session metadata is intentionally limited because individual access-token sessions are not stored.

Still not built: permission matrix UI, provider/model, agent, browser, usage-limit, health and settings management, job cancel/retry, charts.
