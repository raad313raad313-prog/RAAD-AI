# API Documentation

FastAPI's generated OpenAPI documentation is available at `/docs` (Swagger UI) and `/openapi.json` while the service is running.

Main API groups visible in the source:
- Authentication: registration and login routes in `app/main.py`.
- Chat and streaming: chat endpoints in `app/main.py`.
- Chat management: session history, rename/delete operations in `app/main.py`.
- Memory: user memory endpoints in `app/main.py`.
- News: `/news/latest` and `/news/test` in `app/news_routes.py`.
- Health: `/health`.

Request/response schemas and authentication requirements should be inspected from the live OpenAPI document, which is the canonical generated specification. This document intentionally does not invent endpoint contracts.

## Added endpoints (auth required)
POST/GET /api/documents, DELETE /api/documents/{id}, POST /api/documents/ask, POST /auth/password,
POST /auth/logout-all, GET /api/usage, GET /chats/{id}/export, DELETE /chats/{id}/last,
GET /search/chats, PATCH /memory/{id}, POST /api/agents/run, POST /api/vision/analyze

Database migration: `alembic upgrade head`. Tests: `pip install pytest && pytest`.

Sessions: access token 1 hour, refresh token 30 days, single use. POST /auth/refresh, POST /auth/logout,
GET /admin/audit (users listed in ADMIN_USER_IDS).

Projects: GET /projects/{id}, POST /projects/{id}/chats/{chat_id}, POST /projects/{id}/documents/{doc_id},
POST /projects/{id}/memory, DELETE /projects/{id}/memory/{note_id}. Project description = instructions.

## Added in phases 8-10
Jobs and tools: `GET /api/tools`, `POST /api/jobs`. Sign-in: `/auth/mfa` (`setup`, `enable`, `disable`), `/auth/sessions`.
Admin: `/admin/overview`, `/admin/security`, `/admin/health`, `/admin/users/{id}/activity`, `DELETE /admin/users/{id}`.
Status: `/health`, `/health/ready`.
