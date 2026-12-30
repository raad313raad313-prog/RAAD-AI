# Providers and models

1. `pip install -r requirements.txt`
2. Generate a key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and set it as `PROVIDER_ENCRYPTION_KEY` for the web app and workers. Keep it safe: without it stored API keys cannot be read.
3. Back up the database, then `alembic upgrade head`.
4. In `/admin-panel`, add a provider (OpenAI-compatible base URL), then its models.

A registered model is sent to its provider, then to its fallback (at most 3 attempts). Unregistered model IDs keep using the environment configuration, so disabling works only for registered models. Image generation and voice still use environment settings.
