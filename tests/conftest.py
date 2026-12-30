import os
import tempfile

# Always use a throwaway database, never the DATABASE_URL of the developer's shell or server.
# To test against another database on purpose, set TEST_DATABASE_URL.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["JWT_SECRET_KEY"] = "test-only-" + "x" * 40
os.environ["RAAD_FREE_ONLY"] = "false"  # legacy provider tests explicitly exercise opt-in paid-provider mode
for name in ("REDIS_URL", "CELERY_BROKER_URL", "QDRANT_URL", "ADMIN_USER_IDS", "DAILY_AI_LIMIT",
             "REQUIRE_EMAIL_VERIFICATION", "AI_BASE_URL"):
    os.environ.pop(name, None)

import pytest  # noqa: E402
from sqlalchemy import event  # noqa: E402

import app.main as main  # noqa: E402  (import order: avoids main <-> advanced cycle)

if main.engine.dialect.name == "sqlite":
    # SQLite ignores foreign keys unless asked; PostgreSQL always enforces them.
    @event.listens_for(main.engine, "connect")
    def enforce_foreign_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    main._rate_windows.clear()
