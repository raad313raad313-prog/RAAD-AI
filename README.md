# RAAD AI

RAAD AI is a Pashto-first AI assistant with a responsive RTL chat interface and a small FastAPI backend.

## First rebuild scope
- A real end-to-end chat request and response.
- Free-only OpenRouter routing (`openrouter/free` by default); paid model IDs are rejected.
- Clear errors when the provider is unavailable or not configured.
- Basic request validation and per-IP rate limiting.
- No fake controls, placeholder agent catalogue, or unverified feature claims.

## Deploy
Render uses Python, installs `requirements.txt`, and starts `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set `OPENROUTER_API_KEY` in Render. Keep `RAAD_FREE_MODEL=openrouter/free` or use a model ID ending in `:free`. The key is server-side only and must never be added to frontend code or committed to Git.

Health check: `/health`.
