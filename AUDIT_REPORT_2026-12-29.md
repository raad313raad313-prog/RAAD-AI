# RAAD AI audit and change report (2026-12-29)

## Already present (code read; not live-tested)
Auth (Argon2, JWT), chats, streaming, memory, projects CRUD, RSS news, 12 agents, text extraction, PWA.

## Fixed
- Image generation defaulted to a non-image model; IMAGE_MODEL is now required.
- render.yaml lacked DATABASE_URL, JWT_SECRET_KEY, CORS_ORIGINS.
- Existing test failed to collect (circular import; worked around in tests/conftest.py).

## Added
- Parallel/sequential agents with per-agent status, timeout and coordinator synthesis.
- POST /api/vision/analyze, GET /search/chats, PATCH /memory/{id}.
- Tools button in the web UI (agents, vision, file extract, image).

Also added: stored documents with keyword retrieval, password change, logout everywhere,
daily request usage and limit, chat export, edit/regenerate last message, Alembic baseline.

Also added: rotating refresh tokens, audit log of auth events, env-listed admin.

Also added: project chats, files, notes and instructions (used in chat context).

Also added: per-model token totals and provider-reported cost.

Also added: light/dark toggle and partial English, Arabic and Dari UI (main labels only).
Not checked in a browser; translations need native review.

Also added: JSON/XML/HTML text extraction, image ratio/size options, history of 20 images.

Also added: auto agent selection with retry, password reset by SMTP, account export/delete,
admin user disable, security headers, stop generation, AI_BASE_URL provider, Dockerfile and Compose.
Docker, SMTP and custom providers were not run.

## Tests
`pytest`: 11 passed (SQLite, AI mocked). JavaScript syntax check passed.
Not run: live OpenRouter/image calls, PostgreSQL, browser UI, Render deploy.

## Not implemented
Browser automation, voice pipeline upgrade, embeddings/vector search, background jobs,
email verification/admin dashboard UI/full RBAC, graphical usage charts,
full docs set.

## Known risks
- Verify TRUSTED_PROXY_HOPS=1 on Render: if different users share a login limit, the hop count is higher.
- Rate limits are in memory (single instance). /news now requires login.

## Required settings
OPENROUTER_API_KEY, DATABASE_URL, JWT_SECRET_KEY; optional CORS_ORIGINS, IMAGE_MODEL.

NOT production-ready against the full specification.

## Latest round
Fixed: frontend API URL was hard-coded to the production server; now same-origin.
Added: cancellable planned agent jobs, optional email verification, admin page.
Executed: pytest 12 passed; tests/e2e_browser.py (real Chromium, AI mocked) 7 passed.
Still missing: browser automation, real-time voice, vector/embedding search, OCR, Redis workers,
role management, full translation, component tests, full documentation.
