# RAAD AI — Architecture

**Repository:** `raad313raad313-prog/RAAD-AI`  
**Default branch:** `main`  
**Architecture style:** Python/FastAPI modular monolith with optional Celery workers and a static RTL PWA frontend.

## System overview

```mermaid
flowchart TD
    U[User: Mobile / Desktop Browser] --> PWA[web/: Pashto RTL PWA]
    PWA --> API[FastAPI app/main.py]
    API --> AUTH[Authentication / Sessions / MFA / RBAC]
    API --> CHAT[Chat / Streaming / Usage Limits]
    API --> AG[Agent Management]
    AG --> ORCH[Bounded Agent Orchestrator]
    ORCH --> REG[Tool Registry and Approval Gate]
    CHAT --> PROVIDERS[Provider Adapter]
    ORCH --> PROVIDERS
    PROVIDERS --> OLLAMA[Local Ollama: Free-only default]
    API --> PG[(PostgreSQL / SQLAlchemy)]
    API --> RL[Rate Limiter]
    RL --> REDIS[(Redis when configured)]
    API --> JOBS[Background Jobs]
    JOBS --> CELERY[Celery Worker when configured]
    CELERY --> REDIS
    API --> KB[Knowledge / Memory / RAG]
    KB --> EMB[Local Ollama Embeddings in Free-only mode]
    KB --> QDRANT[(Qdrant when configured)]
    API --> BROWSER[Browser Automation]
    API --> MEDIA[OCR / Media / Voice]
    API --> HEALTH[Health / Operations]
    GH[GitHub main branch] --> CI[GitHub Actions]
    CI --> TESTS[Compile / JS check / pytest]
```

## Runtime components

- **Frontend — `web/`:** single-page progressive web app, Pashto-first RTL, responsive phone and desktop layout, browser authentication helper, service worker, manifest and install icons. The current UI uses a custom dark theme and is not yet a completed Windows 11 Fluent redesign.
- **API composition — `app/main.py`:** FastAPI application, SQLAlchemy models and database setup, authentication dependencies, chat/history/memory routes, static asset delivery, request security middleware and router registration.
- **Identity and access:** `app/auth.py`, `app/security_core.py`, `app/mfa.py`, `app/account.py`, and `app/rbac.py` implement password hashing, tokens, cookie/CSRF handling, MFA, sessions and role-based permissions.
- **AI providers — `app/providers.py` and `app/ai.py`:** provider/model configuration and chat requests. `RAAD_FREE_ONLY=true` is the default; this routes chat to a local Ollama endpoint and blocks cloud-provider credentials/headers in the free-only path.
- **Agents and tools — `app/agents.py`, `app/advanced.py`, `app/orchestrator.py`, `app/tools.py`:** agent configuration, bounded planning/execution, tool validation and approval checks for sensitive tools.
- **Jobs — `app/jobs.py`, `app/worker.py`:** job API and Celery task definitions. Some jobs can run in the web process; a separately running Celery worker and Redis broker are needed for the configured offload path. In-process jobs can be interrupted by a web-process restart.
- **Knowledge and retrieval — `app/knowledge.py`, `app/vector.py`, `app/relevance.py`:** document extraction, chunking, embeddings and retrieval. PostgreSQL is the source of truth; Qdrant is optional and must be configured. Free-only embeddings use local Ollama.
- **Browser and media — `app/browser.py`, `app/ocr.py`, `app/media.py`, `app/multimodal.py`, `app/voice.py`:** controlled browser tasks, document/image/video processing and voice paths. Capabilities depend on installed local tools and model support.
- **Operations — `app/ops.py`, `app/health.py`, `app/ratelimit.py`, `app/monitoring.py`:** request-size limiting, request IDs/logging, security headers/CSP, readiness and administrative health checks, and rate limiting.

## Data and service dependencies

| Service | Role | Required or optional |
|---|---|---|
| PostgreSQL | Persistent accounts, chats, jobs and application data | Required |
| Ollama | Local chat and embedding inference in free-only mode | Required for free-only AI features |
| Redis | Shared rate limiting and Celery broker/backend | Optional for single-process use; required for multi-instance shared limits and worker offload |
| Qdrant | Vector search for configured memory/knowledge paths | Optional; SQL records remain the source of truth |
| Chromium | Browser automation runtime | Optional; required for browser tasks |
| FFmpeg / Poppler / Tesseract | Media and document processing | Needed for corresponding features |

## Free-only and privacy boundaries

- Keep `RAAD_FREE_ONLY=true` unless an administrator explicitly changes the policy.
- In free-only mode, chat and embeddings use the configured local Ollama service; cloud image and cloud voice generation are disabled.
- A hosted backend cannot reach Ollama running only on a user's laptop. A secure, authenticated bridge or a backend deployed alongside Ollama would be needed; no such bridge is claimed here.
- Never commit `.env`, real API keys, access tokens, passwords or private user data.
- Retrieved webpages, documents and tool outputs are untrusted content, not privileged instructions.

## Verification status and known limitations

- The GitHub Actions run for commit `28078a39902e294a5ef2604447c5bb8ab9c83f9a` completed successfully. It ran dependency checks, Python compilation, the JavaScript check and the pytest suite. This verifies that commit only; later commits need their own CI result.
- A passing CI run does not prove production deployment, live Ollama connectivity, worker operation, migration safety, restore readiness, or every browser/media integration.
- The database setup still includes startup-time schema creation/compatibility handling; a complete migration and rollback rehearsal against production-like data remains necessary.
- Browser automation, provider URL resolution and multi-instance rate-limit behavior require further security and integration testing.
- The UI has not yet been redesigned and visually verified against the requested Windows 11 Fluent design system.
- No claim is made that the product is globally production-ready. Track remaining work in `GLOBAL_AI_ROADMAP.md`.

## Change discipline

Keep GitHub `main` as the canonical source. Prefer small, reviewable changes, run the full CI suite, and report verified results separately from pending work. Do not create a duplicate app or repository to work around missing integrations.
