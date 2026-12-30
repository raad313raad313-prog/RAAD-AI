# Vector memory and RAG

Set `QDRANT_URL` (and `QDRANT_API_KEY`) to enable. Embeddings use `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY` and `EMBEDDING_MODEL`; the defaults are OpenRouter with `OPENROUTER_API_KEY`. Memory and document text is sent to that provider.

New and changed items are indexed automatically (on the worker when Redis is set). For existing data, or after changing the model, press Reindex or call `POST /api/vector/reindex`. Search: `GET /api/vector/search?query=`.

On Render, use a hosted Qdrant and set the variables on both web and worker.
