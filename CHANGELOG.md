# Changelog

## Unreleased
- Phase 10: CSP, request size limit, request logs, readiness/admin health, indexes (0012), backup script, expired-record cleanup, rate-limit polling fix. See PHASE10_REPORT.md.
- Cookie sign-in with CSRF protection, TOTP MFA, session list, Redis rate limits, single-use email verification (migration 0011). See SECURITY.md.
- Phase 9 (partial): moderator and premium roles, admin overview, security events, user activity and deletion. See PHASE9.md.
- Agent orchestrator with tools and approval, login lockout, admin audit records the actor, provider errors no longer exposed. See AGENT_ORCHESTRATION.md (includes what is untested).

## RAAD AI archive hardening update
- Replaced permissive wildcard CORS with exact origin allow-list configured by `CORS_ORIGINS`; local development defaults are limited to localhost origins.
- Added explicit environment variable documentation and safe blank placeholders to `.env.example`.
- Added bounded dependency version ranges and packages commonly required for document/file parsing (multipart, PDF, DOCX, XLSX/CSV), plus Alembic dependency.
- Added setup, configuration, architecture, API, security and audit documentation.
- Removed any archive entries under directories named `key` or `keys` from delivery process.

No new claims are made for advanced agents, voice, image generation, browser automation, memory vectorization, or complete migration coverage.

## Phase 7 verification (2026-12-30)
- Fixed account deletion for knowledge base owners, admin search with `_`/`%`, a media chat ownership race
  and the `/voice.js` path. Database/API fixes are not yet executed; see PHASE7_TEST_REPORT.md.
- Tests always use a throwaway database; added Pillow, pytest.ini, CI workflow and report scripts.
