# Architecture

- `app/main.py`: FastAPI composition root, ORM models, startup DB setup, auth dependencies, chat/history/memory endpoints, and static/PWA delivery.
- `app/auth.py`: Argon2 password hashing and HS256 JWT encode/decode.
- `app/ai.py`: OpenRouter chat request/stream logic, search tool configuration and news-context handling.
- `app/news_collector.py`: RSS/Atom parsing, URL/date sanitation and Afghanistan relevance classification.
- `app/news_sources.py`: configured RSS publisher registry.
- `app/news_routes.py`: news API endpoints.
- `web/`: single-page RTL PWA client and icons.
- PostgreSQL is the persistence layer; SQLAlchemy ORM models live currently in `main.py`.

This is the inherited modular monolith. Dedicated service/repository boundaries, worker queue, agent orchestration, vector retrieval, and a versioned migration framework remain future work and are explicitly not represented as implemented.

## Phase 10
Request logging, body limit, CSP and health modules are in `app/ops.py` and `app/health.py`.
