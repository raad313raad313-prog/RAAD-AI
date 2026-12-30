# Guide
- Run: `pip install -r requirements.txt`, set DATABASE_URL, JWT_SECRET_KEY, OPENROUTER_API_KEY, then `uvicorn app.main:app`.
- Docker: see README.md. Render: render.yaml, then set the secret variables in the dashboard.
- Agent jobs: POST /api/jobs, GET /api/jobs/{id}, POST /api/jobs/{id}/cancel. In-process; a restart interrupts them.
- Email verification: REQUIRE_EMAIL_VERIFICATION=true plus PUBLIC_URL and SMTP_*. Applies to new accounts.
- Admin: put your user id in ADMIN_USER_IDS, log in, open /admin-panel.
- Tests: `pip install pytest playwright && playwright install chromium`, then `pytest` and `python tests/e2e_browser.py`.
- "Failed to fetch": the frontend now calls its own origin; serve web/ through this backend.
